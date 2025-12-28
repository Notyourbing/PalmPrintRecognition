const app = getApp();
const BASE_URL = "http://47.110.78.224:8000"; 

Page({
  data: {
    userList: [],
    isLoading: false
  },

  onLoad() {
    this.refreshList();
  },

  // 下拉刷新
  onPullDownRefresh() {
    this.refreshList(() => wx.stopPullDownRefresh());
  },

  // 获取用户列表
  refreshList(callback) {
    this.setData({ isLoading: true });
    wx.showLoading({ title: '加载中...' });

    wx.request({
      url: `${BASE_URL}/get_all_users/`,
      method: 'POST',
      success: (res) => {
        if (res.data.status === 'success') {
          this.setData({ userList: res.data.users });
        } else {
          wx.showToast({ title: '获取失败', icon: 'none' });
        }
      },
      fail: () => wx.showToast({ title: '网络错误', icon: 'none' }),
      complete: () => {
        wx.hideLoading();
        this.setData({ isLoading: false });
        if (callback) callback();
      }
    });
  },

  // 选择用户 -> 跳转到详情页
  selectUser(e) {
    const userId = e.currentTarget.dataset.userid;
    // 缓存当前选中的用户
    wx.setStorageSync('last_user_id', userId);
    
    wx.navigateTo({
      url: `/pages/profile/profile?user_id=${userId}`,
    });
  },

  // 悬浮按钮 -> 回首页注册
  goToRegister() {
    wx.reLaunch({
      url: '/pages/index/index?mode=register',
    });
  }
});