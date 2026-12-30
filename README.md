# 光热电站 · 车队运行监测大屏

Vue 3 大屏展示 02 维修车、07 巡检车和 10 清洗车。点击车辆卡片可切换场景焦点，场景工具栏提供全站、车队、机械臂特写和二维图。全站采用 25,594 个定日镜点位。

## 本机查看

在仓库根目录运行下方命令，用 Chrome 或 Edge 打开 [本机大屏](http://127.0.0.1:8080/)。

```sh
python -m http.server 8080 --bind 127.0.0.1
```

前端依赖已放在仓库内。全站场景使用 Three.js，细节模型按需加载。浏览器需支持 WebGL 2 和 DecompressionStream。没有网关时可独立浏览电站、车辆与二维图，实时指标保持空白。

## 只读数据

如需查看实板状态，请在部署大屏的同源站点提供 `GET /api/state`，并在大屏地址末尾加 `?live=1`。静态模式默认不发起数据请求。大屏显示网关返回的车辆状态、上报时间、指标趋势和已有的指令回执。数据过期后隐藏旧读数。点动轨迹根据主板输出估算，不能用于实际定位。

仓库仅包含大屏前端及显示资源。请勿将真实设备数据、配对码或访问凭据提交到仓库。

## 可选的团结引擎视图

`tuanjie/` 保留大屏的 WebGPU 播放器界面。当前开发构建带有 `Not for release` 标记，未随仓库分发。若有可用的对应构建，可在本地将 `webgpu.loader.js`、`webgpu.framework.js`、`webgpu.wasm` 和 `webgpu.data` 放进 `tuanjie/0a907e23a13d93d4/`，用 [WebGPU 入口](http://127.0.0.1:8080/?engine=tuanjie) 查看。加载失败会切回 Three.js。

第三方库的许可见 [Vue](Vue-LICENSE.txt) 和 [Three.js](scene/THREE-LICENSE.txt)。
