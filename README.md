# 计算机视觉课程项目——移动端掌纹识别
## 前端
- 微信小程序 on iPhone
- 微信开发者工具 on MAC

### 前端运行方式
微信开发者工具里面调试，然后手机扫码，记得改接口ip为后端服务器的公网ip
## 后端
python + fastapi （后端需要部署在云服务器上，因为微信小程序连本机很麻烦，而通过http连接带有公网ip的服务器比较容易）

### 后端运行方式
```
cd PalmBackend
pip install requirements.txt
python app.py 
```

## 模型训练
使用autodl服务器的RTX5090训练ROI提取模型和ROI匹配模型，参数权重在后端文件夹里面。

# Demo
录入掌纹前，验证结果：
![](./readmeimages/1.png)

录入掌纹后，验证结果
![](./readmeimages/2.png)

# Algorithm
![](./readmeimages/ROIextraction.png)
![](./readmeimages/ROImatching.png)

