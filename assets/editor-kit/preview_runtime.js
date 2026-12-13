'use strict';
/* Small local-only validation helpers for the design view.
   Nothing here is sent to Haiwell as logic or as a PLC value. */
(function (global) {
  function hex(value) {
    return /^#[0-9A-Fa-f]{6}$/.test(String(value || '').trim());
  }
  function rect(x, y, w, h, maxW, maxH) {
    const nums = [x, y, w, h].map((v) => Number(v));
    if (nums.some((n) => !Number.isFinite(n) || !Number.isInteger(n))) {
      throw new Error('坐标与尺寸必须是整数');
    }
    const cw = Number(maxW) || 1024;
    const ch = Number(maxH) || 600;
    const [l, t, width, height] = nums;
    if (width < 1 || height < 1 || l < 0 || t < 0 || l + width > cw || t + height > ch) {
      throw new Error('矩形超出 ' + cw + '×' + ch + ' 画布或尺寸非法');
    }
    return [l, t, l + width, t + height];
  }
  let counter = 0;
  function instanceId(prefix) {
    counter += 1;
    return 'hw_' + String(prefix || 'obj').replace(/[^A-Za-z0-9_-]/g, '_') + '_' + counter;
  }
  global.HWPreview = { hex: hex, rect: rect, instanceId: instanceId };
})(window);
