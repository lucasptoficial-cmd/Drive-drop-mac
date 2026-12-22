'use strict';
const { contextBridge, ipcRenderer, webUtils } = require('electron');
contextBridge.exposeInMainWorld('driveDrop', {
  state: () => ipcRenderer.invoke('state'),
  saveConfig: (cfg) => ipcRenderer.invoke('save-config', cfg),
  smsSend: (phone) => ipcRenderer.invoke('sms-send', phone),
  smsVerify: (phone, code) => ipcRenderer.invoke('sms-verify', phone, code),
  logout: () => ipcRenderer.invoke('logout'),
  chooseFiles: () => ipcRenderer.invoke('choose-files'),
  chooseFolder: () => ipcRenderer.invoke('choose-folder'),
  fileInfo: (files) => ipcRenderer.invoke('file-info', files),
  space: (dest) => ipcRenderer.invoke('space', dest),
  test: (dest) => ipcRenderer.invoke('test', dest),
  upload: (dest, files) => ipcRenderer.invoke('upload', dest, files),
  onProgress: (cb) => ipcRenderer.on('upload-progress', (_e, data) => cb(data)),
  pathForFile: (file) => { try { return webUtils.getPathForFile(file); } catch { return file.path || ''; } },
});
