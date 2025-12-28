# app.py
import os
import cv2
import torch
import numpy as np
import pickle
import time
from fastapi import FastAPI, File, UploadFile, Form
from ultralytics import YOLO
from mobilefacenet import MobileFaceNet
import torchvision.transforms as transforms
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="掌纹识别后端", description="升级版：含质量检测与特征融合")

# === 全局配置 ===
DEVICE = "cpu"  # 如果有GPU请改为 "cuda"
# 确保文件存在，否则请修改路径
YOLO_MODEL_PATH = "best.pt" 
FEATURE_MODEL_PATH = "verifier.pth"
DB_FILE = "registered.pkl"
DEBUG_ROOT = "debug_images"
MAX_SAMPLES = 5

# 阈值配置
TH_VERIFY = 0.6      # 验证通过阈值
TH_CONSISTENCY = 0.7   # 注册时一致性检查阈值（需比验证阈值稍高）
TH_BLUR = 30.0          # 模糊检测阈值 (拉普拉斯方差)
TH_DARK = 40            # 亮度检测下限
TH_BRIGHT = 230         # 亮度检测上限

# 创建调试目录
os.makedirs(DEBUG_ROOT, exist_ok=True)

# === 模型加载 ===
print("正在加载 YOLO 模型...")
YOLO_MODEL = YOLO(YOLO_MODEL_PATH)

print("正在加载 MobileFaceNet 模型...")
FEATURE_MODEL = MobileFaceNet(embedding_size=512)
if os.path.exists(FEATURE_MODEL_PATH):
    FEATURE_MODEL.load_state_dict(torch.load(FEATURE_MODEL_PATH, map_location=DEVICE))
else:
    print(f"警告: 未找到 {FEATURE_MODEL_PATH}，使用随机权重（仅用于测试流程）")
FEATURE_MODEL.eval()
FEATURE_MODEL.to(DEVICE)

# === 数据库加载与迁移 ===
def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "rb") as f:
            data = pickle.load(f)
            # --- 数据结构迁移逻辑 (旧版 List -> 新版 Dict) ---
            new_data = {}
            for uid, content in data.items():
                if isinstance(content, list):
                    # 旧版格式，计算均值并转换
                    feats = np.array(content)
                    template = np.mean(feats, axis=0)
                    template /= np.linalg.norm(template) # 归一化
                    new_data[uid] = {
                        "samples": content,
                        "template": template.tolist()
                    }
                else:
                    new_data[uid] = content
            return new_data
    return {}

REGISTERED = load_db()

def save_db():
    with open(DB_FILE, "wb") as f:
        pickle.dump(REGISTERED, f)

# === 核心算法函数 ===

def check_image_quality(image):
    """
    检查图像质量
    Returns: (bool, str) -> (Passed, Reason)
    """
    if image is None:
        return False, "图像为空"
    
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    
    # 1. 亮度检测
    mean_bright = np.mean(gray)
    if mean_bright < TH_DARK:
        return False, f"光线过暗 (亮度: {int(mean_bright)})"
    if mean_bright > TH_BRIGHT:
        return False, f"光线过曝 (亮度: {int(mean_bright)})"
        
    # 2. 模糊检测 (拉普拉斯算子)
    blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
    if blur_score < TH_BLUR:
        return False, f"图像模糊，请稳住手掌 (得分: {int(blur_score)})"
        
    return True, "OK"

def extract_aligned_roi(image, A, B, C):
    AB = B - A
    AB_len = np.linalg.norm(AB)
    if AB_len < 10:
        return None

    O = (A + B) / 2
    Y_raw = C - O  # 指向掌心
    Y_raw = Y_raw / np.linalg.norm(Y_raw)

    # 计算 ROI 中心和尺寸（论文 Algorithm 1）
    roi_center = O + 1.5 * AB_len * Y_raw
    roi_size = int(2.5 * AB_len)
    half = roi_size // 2

    angle = np.degrees(np.arctan2(Y_raw[0], Y_raw[1]))
    M = cv2.getRotationMatrix2D((roi_center[0], roi_center[1]), -angle, 1.0)
    rotated = cv2.warpAffine(image, M, (image.shape[1], image.shape[0]), flags=cv2.INTER_LINEAR)

    cx, cy = int(roi_center[0]), int(roi_center[1])
    x1, y1 = cx - half, cy - half
    x2, y2 = x1 + roi_size, y1 + roi_size

    if x1 < 0 or y1 < 0 or x2 > rotated.shape[1] or y2 > rotated.shape[0]:
        return None
    return rotated[y1:y2, x1:x2]

def extract_feature(roi_img):
    """ ROI -> 512维特征向量 """
    transform = transforms.Compose([
        transforms.ToPILImage(),
        transforms.Resize((224, 224)), # 这里也可以改为 (112, 112) 取决于你的模型训练输入
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])
    ])
    
    roi_rgb = cv2.cvtColor(roi_img, cv2.COLOR_BGR2RGB)
    img_tensor = transform(roi_rgb).unsqueeze(0).to(DEVICE)
    
    with torch.no_grad():
        feat = FEATURE_MODEL(img_tensor)
        feat = torch.nn.functional.normalize(feat, p=2, dim=1)
    
    return feat.cpu().numpy().flatten()

def compute_template(samples):
    """ 计算特征样本的中心向量（特征融合） """
    if not samples:
        return None
    mat = np.array(samples)
    mean_vec = np.mean(mat, axis=0)
    norm = np.linalg.norm(mean_vec)
    return (mean_vec / norm).tolist()

def process_image_pipeline(image, save_prefix=None):
    """ 
    统一的处理管线：图像 -> 质量检测 -> YOLO -> ROI -> Feature 
    Returns: 
       success (bool)
       result (feature or error_msg)
       roi_img (for debug saving)
    """
    # 1. 全局质量检测
    is_good, reason = check_image_quality(image)
    if not is_good:
        return False, reason, None

    # 2. YOLO 检测
    results = YOLO_MODEL(image, verbose=False) # verbose=False 减少日志
    if not results or len(results[0].boxes) == 0:
        return False, "未检测到手掌", None
    
    # 3. 解析关键点
    boxes = results[0].boxes
    fingergaps, palmcenter = [], None
    
    for i in range(len(boxes)):
        cls = int(boxes.cls[i].item())
        x1, y1, x2, y2 = map(float, boxes.xyxy[i])
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        
        # 假设 0: FingerGap, 1: PalmCenter (请根据你的 yaml 配置调整)
        if cls == 0:
            fingergaps.append((cx, cy))
        elif cls == 1:
            palmcenter = (cx, cy)
            
    if len(fingergaps) < 2 or palmcenter is None:
        return False, "关键点不完整 (需2个指缝+1个掌心)", None

    # 4. 寻找距离最远的两个指缝 (A, B)
    best_dist = -1
    A, B = None, None
    for i in range(len(fingergaps)):
        for j in range(i + 1, len(fingergaps)):
            p1 = np.array(fingergaps[i])
            p2 = np.array(fingergaps[j])
            dist = np.linalg.norm(p2 - p1)
            if dist > best_dist:
                best_dist = dist
                A, B = p1, p2
    
    C = np.array(palmcenter)
    
    # 5. 提取 ROI
    roi = extract_aligned_roi(image, A, B, C)
    if roi is None or roi.size == 0:
        return False, "ROI 提取失败 (姿态可能不正)", None

    # 6. ROI 质量复检 (防止截取到模糊区域)
    # is_roi_good, roi_reason = check_image_quality(roi)
    # if not is_roi_good:
    #     return False, f"ROI区域{roi_reason}", roi

    # 保存调试图
    if save_prefix:
        cv2.imwrite(f"{save_prefix}_orig.jpg", image)
        cv2.imwrite(f"{save_prefix}_roi.jpg", roi)
        # 绘制关键点图
        det_img = image.copy()
        cv2.circle(det_img, (int(C[0]), int(C[1])), 5, (0,0,255), -1) # Red Palm
        cv2.circle(det_img, (int(A[0]), int(A[1])), 5, (0,255,0), -1) # Green Gap
        cv2.circle(det_img, (int(B[0]), int(B[1])), 5, (0,255,0), -1)
        cv2.imwrite(f"{save_prefix}_det.jpg", det_img)

    # 7. 特征提取
    feat = extract_feature(roi)
    return True, feat, roi


# === API 接口 ===

@app.post("/register/")
async def register(user_id: str = Form(...), file: UploadFile = File(...)):
    """ 注册接口：包含质量控制和一致性检查 """
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    # 准备调试路径
    user_debug_dir = os.path.join(DEBUG_ROOT, user_id)
    os.makedirs(user_debug_dir, exist_ok=True)
    timestamp = int(time.time())
    
    # 执行处理管线
    success, result, _ = process_image_pipeline(image, save_prefix=f"{user_debug_dir}/{timestamp}")
    
    if not success:
        return {"status": "fail", "msg": result}
    
    new_feat = result # 这是一个 512 维 numpy 数组

    # 初始化用户数据
    if user_id not in REGISTERED:
        REGISTERED[user_id] = {"samples": [], "template": None}
    
    user_record = REGISTERED[user_id]
    current_samples = user_record["samples"]

    # --- 核心改进：一致性检查 ---
    if len(current_samples) > 0:
        # 必须与当前的模板足够相似，才允许录入
        # 使用当前的 template 进行比对 (如果没有 template 就用第一张)
        ref_feat = np.array(user_record["template"]) if user_record["template"] else np.array(current_samples[0])
        sim = np.dot(new_feat, ref_feat)
        
        if sim < TH_CONSISTENCY:
            return {
                "status": "fail", 
                "msg": f"手势不一致 (相似度: {sim:.2f})，请保持同一只手姿态",
                "count": len(current_samples)
            }

    # 存入数据库
    if len(current_samples) < MAX_SAMPLES:
        current_samples.append(new_feat.tolist())
        # 更新融合模板
        user_record["template"] = compute_template(current_samples)
        save_db()
        
        return {
            "status": "success", 
            "count": len(current_samples),
            "msg": "录入成功"
        }
    else:
        return {"status": "fail", "msg": "注册已完成", "count": MAX_SAMPLES}

@app.post("/verify/")
async def verify(file: UploadFile = File(...)):
    """ 验证接口：基于融合模板匹配 """
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    
    # 验证模式下不强制保存调试图，除非为了debug
    success, result, _ = process_image_pipeline(image)
    
    if not success:
        return {"status": "fail", "msg": result, "score": 0.0}
    
    query_feat = result
    
    best_score = -1.0
    best_user = "Unknown"

    # --- 核心改进：与 Template 比对 ---
    for user_id, record in REGISTERED.items():
        if record["template"] is None:
            continue
            
        template_feat = np.array(record["template"])
        score = np.dot(query_feat, template_feat)
        
        if score > best_score:
            best_score = score
            best_user = user_id

    # 结果判定
    if best_score >= TH_VERIFY:
        return {
            "status": "success", 
            "user_id": best_user, 
            "score": float(best_score),
            "msg": "验证通过"
        }
    else:
        # 如果分数太低，返回具体建议
        msg = "验证失败"
        if best_score < 0.3:
            msg = "未检测到匹配掌纹"
        return {
            "status": "fail", 
            "score": float(best_score), 
            "msg": msg
        }

# === 新增：用户管理接口 ===

@app.post("/get_profile/")
async def get_profile(user_id: str = Form(...)):
    """ 获取用户的注册详情 """
    if user_id not in REGISTERED:
        return {"status": "fail", "msg": "用户未注册"}
    
    record = REGISTERED[user_id]
    samples = record["samples"]
    
    # 构建样本列表（由于旧版没存时间，这里仅返回索引）
    sample_list = []
    for idx, _ in enumerate(samples):
        sample_list.append({
            "id": idx,  # 这里的 id 就是它在列表中的索引
            "name": f"掌纹样本 #{idx + 1}",
            "status": "已生效"
        })
    
    return {
        "status": "success",
        "user_id": user_id,
        "count": len(samples),
        "samples": sample_list
    }

@app.post("/delete_sample/")
async def delete_sample(user_id: str = Form(...), sample_index: int = Form(...)):
    """ 删除指定样本并更新模板 """
    if user_id not in REGISTERED:
        return {"status": "fail", "msg": "用户不存在"}
    
    record = REGISTERED[user_id]
    current_samples = record["samples"]
    
    if sample_index < 0 or sample_index >= len(current_samples):
        return {"status": "fail", "msg": "无效的样本索引"}
    
    # 1. 删除样本
    current_samples.pop(sample_index)
    
    # 2. 重新计算融合模板 (Feature Fusion)
    if len(current_samples) > 0:
        record["template"] = compute_template(current_samples)
    else:
        record["template"] = None # 删光了
        
    save_db() # 保存到磁盘
    
    return {
        "status": "success", 
        "msg": "删除成功，模板已更新", 
        "count": len(current_samples)
    }

# app.py

@app.post("/delete_user/")
async def delete_user(user_id: str = Form(...)):
    """ 彻底删除指定用户的所有数据 """
    if user_id not in REGISTERED:
        return {"status": "fail", "msg": "用户不存在"}
    
    # 1. 从内存字典中删除
    del REGISTERED[user_id]
    
    # 2. 保存更改到磁盘
    save_db()
    
    # 3. (可选) 如果你想连调试图片也一起删了，可以加这行
    import shutil
    user_dir = os.path.join(DEBUG_ROOT, user_id)
    if os.path.exists(user_dir):
        shutil.rmtree(user_dir)
    
    return {
        "status": "success", 
        "msg": f"用户 {user_id} 已成功注销"
    }

@app.post("/get_all_users/")
async def get_all_users():
    """ 获取所有已注册用户的ID列表 """
    user_list = list(REGISTERED.keys())
    # 按字母顺序排序，方便查找
    user_list.sort()
    
    return {
        "status": "success",
        "count": len(user_list),
        "users": user_list
    }

if __name__ == "__main__":
    import uvicorn
    # 启动命令: python app.py
    uvicorn.run(app, host="0.0.0.0", port=8000)
