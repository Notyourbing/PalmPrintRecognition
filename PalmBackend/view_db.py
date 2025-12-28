import pickle

with open("registered.pkl", "rb") as f:
    data = pickle.load(f)

print(f"共注册用户数: {len(data)}")
for user_id, feats in data.items():
    print(f"用户 '{user_id}': 注册了 {len(feats)} 个特征向量")
    for i, feat in enumerate(feats):
        print(f"  - 特征 {i+1}: 维度 {len(feat)}, 前5维: {feat[:5]}")
