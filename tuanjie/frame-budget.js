'use strict';

// Flow F's frame-time budget, used for the dashboard overview and V02 chase camera.
function flowFrameBudget() {
  const budgets = {overview:20, drive:18.5};
  let scale = 1, slow = 0, fast = 0, grace = 4, average = 0;
  let recovery = 0, resistance = 0;
  function settle() {
    slow = fast = average = 0;
    grace = 4;
  }
  return {
    get scale() { return scale; },
    settle,
    reset() { scale = 1; recovery = resistance = 0; settle(); },
    update(fps, mode) {
      if (!Number.isFinite(fps) || fps<=0) { slow = fast = average = 0; return false; }
      if (grace>0) { grace--; return false; }
      const budget = budgets[mode];
      const ms = Math.min(100,1000/fps);
      average = average ? average+.36*(ms-average) : ms;
      slow = ms>budget*1.18 && average>budget*1.18 ? slow+1 : 0;
      fast = ms<budget*.96 && average<budget*.96 ? fast+1 : 0;
      if (recovery>0) recovery--;
      if (slow>=3 && scale>.625) {
        scale-=.125;
        if (recovery>0) resistance=Math.min(30,resistance+10);
        recovery=0;
      } else if (fast>=10+resistance && scale<1) {
        scale+=.125;
        if (!recovery) resistance=Math.max(0,resistance-5);
        recovery=14;
      } else return false;
      settle();
      return true;
    }
  };
}
