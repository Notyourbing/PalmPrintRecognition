const app = getApp();
const BASE_URL = "http://47.110.78.224:8000"; 

Page({
  data: {
    userId: '',
    sampleList: [],
    isLoading: true
  },

  onLoad(options) {
    // 假设从上一页传过来 userId，或者从本地缓存取
    // 这里为了演示，如果没有传，就弹窗让用户输一个（方便调试）
    const uid = options.user_id || wx.getStorageSync('last_user_id');
    
    if (uid) {
      this.setData({ userId: uid });
      this.fetchProfile(uid);
    } else {
      wx.showModal({
        title: '请输入用户名',
        editable: true,
        success: (res) => {
          if (res.confirm && res.content) {
            this.setData({ userId: res.content });
            wx.setStorageSync('last_user_id', res.content);
            this.fetchProfile(res.content);
          }
        }
      });
    }
  },

  // 获取用户数据
  fetchProfile(uid) {
    wx.showLoading({ title: '加载中...' });
    wx.request({
      url: `${BASE_URL}/get_profile/`,
      method: 'POST',
      header: { 'content-type': 'application/x-www-form-urlencoded' },
      data: { user_id: uid },
      success: (res) => {
        if (res.data.status === 'success') {
          this.setData({ sampleList: res.data.samples });
        } else {
          wx.showToast({ title: res.data.msg, icon: 'none' });
        }
      },
      fail: () => wx.showToast({ title: '网络错误', icon: 'none' }),
      complete: () => {
        wx.hideLoading();
        this.setData({ isLoading: false });
      }
    });
  },

  // 删除样本
  deleteSample(e) {
    const index = e.currentTarget.dataset.index; // 这里的 index 是数组下标
    const item = this.data.sampleList[index];
    
    wx.showModal({
      title: '确认删除',
      content: `确定要删除 ${item.name} 吗？删除后将重新计算您的特征模板。`,
      confirmColor: '#ff4d4f',
      success: (res) => {
        if (res.confirm) {
          this.requestDelete(index);
        }
      }
    });
  },

  requestDelete(idx) {
    wx.showLoading({ title: '删除中...' });
    wx.request({
      url: `${BASE_URL}/delete_sample/`,
      method: 'POST',
      header: { 'content-type': 'application/x-www-form-urlencoded' },
      data: { 
        user_id: this.data.userId,
        sample_index: idx // 传给后端的是列表索引
      },
      success: (res) => {
        if (res.data.status === 'success') {
          wx.showToast({ title: '删除成功', icon: 'success' });
          // 重新加载列表
          this.fetchProfile(this.data.userId);
        } else {
          wx.showToast({ title: res.data.msg, icon: 'none' });
        }
      },
      complete: () => wx.hideLoading()
    });
  },

  // 用户点击“注销用户”
  deleteUser() {
    wx.showModal({
      title: '⚠️ 危险操作',
      content: `确定要注销用户 "${this.data.userId}" 吗？\n所有已录入的掌纹数据将被永久删除，无法恢复。`,
      confirmColor: '#ff4d4f', // 确认按钮变红
      confirmText: '确认注销',
      success: (res) => {
        if (res.confirm) {
          this.requestDeleteUser();
        }
      }
    });
  },

  // 发送删除请求
  requestDeleteUser() {
    wx.showLoading({ title: '注销中...' });
    wx.request({
      url: `${BASE_URL}/delete_user/`,
      method: 'POST',
      header: { 'content-type': 'application/x-www-form-urlencoded' },
      data: { user_id: this.data.userId },
      success: (res) => {
        if (res.data.status === 'success') {
          wx.showToast({ title: '注销成功', icon: 'success' });
          
          // 清除本地缓存的用户记录
          wx.removeStorageSync('last_user_id');
          
          // 1.5秒后返回首页，并重置首页状态
          setTimeout(() => {
            wx.reLaunch({
              url: '/pages/index/index',
            });
          }, 1500);
        } else {
          wx.showToast({ title: res.data.msg, icon: 'none' });
        }
      },
      fail: () => wx.showToast({ title: '网络错误', icon: 'none' }),
      complete: () => wx.hideLoading()
    });
  },

  goBackRegister() {
    wx.navigateBack(); // 返回首页继续录入
  },

  // 切换用户
  switchUser() {
    // 清除当前的缓存，防止自动跳回来
    wx.removeStorageSync('last_user_id');
    
    // 跳转到用户列表，使用 redirectTo 避免层级过深
    wx.redirectTo({
      url: '/pages/users/users',
    });
  },
});