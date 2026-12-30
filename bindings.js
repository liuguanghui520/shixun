'use strict';
// 填入现场确认的编号对照。左边是网关原始编号，右边是模型镜位，例如 '42':'H00017'。
// 保持为空时只定位网关直接上报的 Hxxxxx 镜位，不推测数字编号的含义。
const mirrorBindings = {
  fault: {},
  inspection: {}
};
