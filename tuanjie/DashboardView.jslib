mergeInto(LibraryManager.library, {
  CarTwinDashboardReady__sig: 'v',
  CarTwinDashboardReady: function () {
    var host = Module['carTwinInput'];
    if (host && host.live()) host.emit('car-dashboard-ready', {mirrorFocus:true,routeView:true,fleetView:true,mirrorInteraction:true});
  },
  CarTwinDashboardFleetProjection__sig: 'vffff',
  CarTwinDashboardFleetProjection: function (x, y, east, north) {
    var host = Module['carTwinInput'];
    if (host && host.live()) host.emit('car-dashboard-fleet', {x:x,y:y,east:east,north:north});
  },
  CarTwinDashboardMirrorPicked__sig: 'vi',
  CarTwinDashboardMirrorPicked: function (mirror) {
    var host = Module['carTwinInput'];
    if (host && host.live()) host.emit('car-dashboard-mirror-picked', {mirror:mirror});
  }
});
