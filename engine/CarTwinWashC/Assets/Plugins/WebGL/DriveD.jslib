mergeInto(LibraryManager.library, {
  CarDriveD__sig: 'vi',
  CarDriveD: function (json) {
    var host = Module['carTwinInput'];
    if (host && host.live() && json) {
      host.emit('car-drive-d', JSON.parse(UTF8ToString(json)));
    }
  }
});
