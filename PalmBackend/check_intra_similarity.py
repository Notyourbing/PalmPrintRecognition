import pickle
import os
import numpy as np

DB_FILE = "registered.pkl"

def cosine_similarity(v1, v2):
    """计算余弦相似度"""
    # 转换为 numpy 数组
    v1 = np.array(v1)
    v2 = np.array(v2)
    
    # 计算模长
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
        
    # 计算点积除以模长乘积
    return np.dot(v1, v2) / (norm1 * norm2)

def main():
    if not os.path.exists(DB_FILE):
        print(f"❌ 数据库文件 {DB_FILE} 不存在。")
        return

    print(f"📂 正在加载数据库: {DB_FILE} ...")
    with open(DB_FILE, "rb") as f:
        registered = pickle.load(f)

    if not registered:
        print("⚠️ 数据库为空。")
        return

    users = list(registered.keys())
    print(f"\n📋 用户列表:")
    
    # === 修改点 1: 适配字典结构来获取样本数量 ===
    valid_users = []
    for i, u in enumerate(users, 1):
        user_data = registered[u]
        
        # 兼容性检查：如果是新版结构(dict)，取 samples；如果是旧版(list)，直接取长度
        if isinstance(user_data, dict) and "samples" in user_data:
            count = len(user_data["samples"])
            is_new_version = True
        elif isinstance(user_data, list):
            count = len(user_data)
            is_new_version = False
        else:
            count = 0
            is_new_version = False
            
        print(f"  {i}. {u} (共 {count} 张) {'[新版数据]' if is_new_version else '[旧版数据]'}")
        if count > 0:
            valid_users.append(u)

    if not valid_users:
        print("\n⚠️ 没有包含有效样本的用户。")
        return

    # 选择用户
    while True:
        user_id = input("\n👉 请输入要分析的用户名: ").strip()
        if user_id in registered:
            break
        print(f"⚠️ 用户 '{user_id}' 不存在。")

    # === 修改点 2: 正确提取特征向量列表 ===
    user_data = registered[user_id]
    if isinstance(user_data, dict) and "samples" in user_data:
        feats = user_data["samples"]
    elif isinstance(user_data, list):
        feats = user_data
    else:
        print("❌ 数据格式无法识别。")
        return

    n = len(feats)
    if n < 2:
        print(f"⚠️ 用户 '{user_id}' 只注册了 {n} 张图，无法计算两两相似度。")
        return

    print(f"\n🔍 正在计算用户 '{user_id}' 的 {n} 张掌纹两两相似度...\n")
    print("-" * 40)

    # 计算所有两两组合
    similarities = []
    for i in range(n):
        for j in range(i + 1, n):
            sim = cosine_similarity(feats[i], feats[j])
            similarities.append(sim)
            print(f"  📸 图片 {i+1} vs 图片 {j+1}: \t{sim:.4f}")

    # 统计
    avg_sim = np.mean(similarities)
    min_sim = np.min(similarities)
    max_sim = np.max(similarities)
    var_sim = np.var(similarities) # 方差，看稳不稳定

    print("-" * 40)
    print(f"📊 统计结果：")
    print(f"  平均相似度 (Mean): \t{avg_sim:.4f}")
    print(f"  最小相似度 (Min):  \t{min_sim:.4f}")
    print(f"  最大相似度 (Max):  \t{max_sim:.4f}")
    print(f"  稳定性 (方差):     \t{var_sim:.6f}")

    # === 修改点 3: 更新判定阈值 (适配新训练的模型) ===
    # 注意：你的新模型加了 Margin=0.35，区分度变高了，
    # 同一个人的相似度通常会比旧模型稍微低一点点，但也不会太低。
    # 0.60 是一个比较安全的“强一致”分界线。
    
    print(f"\n⚖️  判定结论 (基于新模型):")
    if min_sim >= 0.60:
        print("  🟢 [极佳] 所有样本高度一致，特征质量非常高。")
    elif min_sim >= 0.50 and avg_sim >= 0.60:
        print("  🟡 [良好] 整体一致，个别图片存在姿态或光照差异，但不影响识别。")
    elif avg_sim >= 0.45:
        print("  🟠 [一般] 存在明显差异，可能会导致识别分数波动。建议重新注册质量较差的样本。")
    else:
        print("  🔴 [较差] 样本间差异巨大！这可能不是同一只手，或者拍摄环境极其恶劣。")

if __name__ == "__main__":
    main()
