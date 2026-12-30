mergeInto(LibraryManager.library, {
  CarWashC__sig: 'vi',
  CarWashC: function (json) {
    var host = Module['carTwinInput'];
    if (host && host.live() && json) {
      host.emit('car-washc', JSON.parse(UTF8ToString(json)));
    }
  }
});
