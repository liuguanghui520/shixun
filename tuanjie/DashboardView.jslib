mergeInto(LibraryManager.library, {
  CarTwinDashboardReady__sig: 'v',
  CarTwinDashboardReady: function () {
    var host = Module['carTwinInput'];
    if (host && host.live()) host.emit('car-dashboard-ready', {mirrorFocus:true,routeView:true,fleetView:true});
  },
  CarTwinDashboardFleetProjection__sig: 'vffff',
  CarTwinDashboardFleetProjection: function (x, y, east, north) {
    var host = Module['carTwinInput'];
    if (host && host.live()) host.emit('car-dashboard-fleet', {x:x,y:y,east:east,north:north});
  }
});
