# Flow F 前端

入口为 [src/App.vue](src/App.vue)。请在上一级 web 目录按 package-lock.json 安装依赖。在交接包根目录使用[网页独立出包流程](../../Handoff/Development.md)复用已经编译的引擎。正式启动从[项目根目录](../../README.md)进行。

单独运行 Vite 不提供模拟 API 或 WebGPU 二进制。驾驶协议仍使用 SetDriveD 和 car-drive-d。[流程控制](src/flowF.js)与[全屏界面](src/FlowFOverlay.vue)共用驾驶回执。网页专项回归应加载交接包的 E 版夹具，旧版 scene.test.js 单独运行有不适用的用例。
