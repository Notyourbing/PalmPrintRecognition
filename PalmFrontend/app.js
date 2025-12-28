// app.js
App({
  onLaunch() {
    // 模拟数据库：存储用户注册的特征（实际项目中应存后端）
    this.globalData = {
      registeredFeatures: [] // { id: 'user1', features: [feat1, feat2, feat3] }
    };
  }
});