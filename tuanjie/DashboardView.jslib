mergeInto(LibraryManager.library, {
  CarTwinDashboardReady__sig: 'v',
  CarTwinDashboardReady: function () {
    var host = Module['carTwinInput'];
    if (host && host.live()) host.emit('car-dashboard-ready', {mirrorFocus:true,routeView:true});
  }
});
