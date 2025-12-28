// pages/index/index.js
const app = getApp();
// 请替换为你真实的后端地址，注意真机调试需要 HTTPS，或者在开发者工具详情里勾选“不校验合法域名”
const BASE_URL = "http://47.110.78.224:8000"; 

Page({
  data: {
    currentMode: 'verify', // 'register' | 'verify'
    registeringUser: '',
    registeredCount: 0,
    maxRegister: 5,
    isScanning: false, // 是否正在处理请求
    statusMsg: '准备就绪',
    statusType: 'msg-normal', // msg-normal, msg-success, msg-error, msg-warn
    flashMode: 'torch',
  },

  onLoad() {
    this.ctx = wx.createCameraContext();
  },

  // 切换模式按钮
  switchMode() {
    if (this.data.currentMode === 'verify') {
      this.startRegisterFlow();
    } else {
      this.setData({
        currentMode: 'verify',
        statusMsg: '切换到验证模式',
        statusType: 'msg-normal',
        registeredCount: 0
      });
    }
  },

  // 开始注册流程
  startRegisterFlow() {
    wx.showModal({
      title: '新用户注册',
      content: '',
      editable: true,
      placeholderText: '请出入用户名(例如: user888)',
      success: (res) => {
        if (res.confirm && res.content.trim()) {
          this.setData({
            currentMode: 'register',
            registeringUser: res.content.trim(),
            registeredCount: 0,
            statusMsg: `请录入第 1 张，共 ${this.data.maxRegister} 张`,
            statusType: 'msg-normal'
          });
        }
      }
    });
  },

// 替换原来的 takePhoto 函数
takePhoto() {
  if (this.data.isScanning) return;
  
  // 使用 wx.chooseMedia 强制调用原生相机
  wx.chooseMedia({
    count: 1,
    mediaType: ['image'],
    sourceType: ['camera'], // 只允许拍照
    camera: 'back',
    sizeType: ['original'], // 🔴 核心：强制使用原图，绝不压缩
    success: (res) => {
      const filePath = res.tempFiles[0].tempFilePath;
      
      // 打印看一下分辨率，iPhone 17 上应该能达到 3000x4000+
      wx.getImageInfo({
          src: filePath,
          success: (info) => console.log(`📸 原生相机分辨率: ${info.width} x ${info.height}`)
      });

      this.setData({ isScanning: true, statusMsg: '正在分析...', statusType: 'msg-normal' });
      
      if (this.data.currentMode === 'register') {
        this.uploadRegister(filePath);
      } else {
        this.uploadVerify(filePath);
      }
    },
    fail: (err) => {
       console.log("用户取消或失败", err);
    }
  })
},

  // 上传注册
  uploadRegister(filePath) {
    wx.uploadFile({
      url: `${BASE_URL}/register/`,
      filePath: filePath,
      name: "file",
      formData: { user_id: this.data.registeringUser },
      success: (res) => {
        try {
          const data = JSON.parse(res.data);
          
          if (data.status === "success") {
            // 成功录入一张
            wx.vibrateShort({ type: 'medium' }); // 成功震动
            
            this.setData({
              registeredCount: data.count,
              statusMsg: data.msg || `录入成功 (${data.count}/${this.data.maxRegister})`,
              statusType: 'msg-success'
            });

            // 检查是否完成
            if (data.count >= this.data.maxRegister) {
              setTimeout(() => {
                wx.showToast({ title: '注册完成', icon: 'success' });
                this.setData({
                  currentMode: 'verify',
                  statusMsg: '注册完成，请进行验证',
                  statusType: 'msg-normal'
                });
              }, 1500);
            }
          } else {
            // 失败（模糊、不一致等）
            this.handleBackendError(data.msg);
          }
        } catch (e) {
          this.updateStatus('服务器响应解析错误', 'msg-error');
        }
      },
      fail: () => this.updateStatus('网络连接超时', 'msg-error'),
      complete: () => this.setData({ isScanning: false })
    });
  },

  // 上传验证
  uploadVerify(filePath) {
    wx.uploadFile({
      url: `${BASE_URL}/verify/`,
      filePath: filePath,
      name: "file",
      success: (res) => {
        try {
          const data = JSON.parse(res.data);
          if (data.status === "success") {
            wx.vibrateLong(); // 验证成功长震动
            const scorePercent = (data.score * 100).toFixed(1);
            this.updateStatus(`✅ 验证通过: ${data.user_id} (${scorePercent}%)`, 'msg-success');
          } else {
            wx.vibrateShort({ type: 'heavy' }); // 失败短震动
            // 如果后端返回了具体 msg (如模糊)，显示 msg，否则显示分数
            const msg = data.msg ? data.msg : `验证失败 (相似度 ${(data.score * 100).toFixed(1)}%)`;
            this.updateStatus(`❌ ${msg}`, 'msg-error');
          }
        } catch (e) {
          this.updateStatus('服务器响应异常', 'msg-error');
        }
      },
      fail: () => this.updateStatus('网络连接失败', 'msg-error'),
      complete: () => this.setData({ isScanning: false })
    });
  },

  // 处理后端返回的逻辑错误
  handleBackendError(msg) {
    wx.vibrateShort({ type: 'heavy' }); // 错误震动反馈
    
    // 根据关键词优化展示
    let displayType = 'msg-error';
    if (msg.includes('模糊') || msg.includes('暗')) {
      displayType = 'msg-warn'; // 质量问题用警告色
    }
    
    this.updateStatus(msg || '操作失败', displayType);
  },

  updateStatus(msg, type) {
    this.setData({ statusMsg: msg, statusType: type });
  },

  // 跳转到个人中心
  goToProfile() {
    // 假设当前正在录入或验证的用户就是目标用户
    const uid = this.data.registeringUser || ''; 
    wx.navigateTo({
      url: `/pages/profile/profile?user_id=${uid}`,
    });
  },
  // 跳转到用户列表页
  goToUserList() {
    wx.navigateTo({
      url: '/pages/users/users',
    });
  },

});
