'use strict'
const { contextBridge, ipcRenderer } = require('electron')
contextBridge.exposeInMainWorld('desktop', {
  get: () => ipcRenderer.invoke('get'),
  set: x => ipcRenderer.invoke('set', x),
  notify: (text, hash) => ipcRenderer.send('notify', String(text), hash ? String(hash) : ''),
  onGo: cb => { ipcRenderer.on('go', (_, hash) => cb(String(hash))) },
  mini: () => ipcRenderer.send('mini'),
  fit: h => ipcRenderer.send('fit', +h),
  front: hash => ipcRenderer.send('front', String(hash)),
  speech: () => ipcRenderer.send('speech'),
  again: () => ipcRenderer.send('again'),
  log: () => ipcRenderer.send('log'),
})
