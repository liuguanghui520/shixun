// The owning host checks canvas identity and annotates event detail with
// canvasId synchronously. An old player can never publish into a new one.
mergeInto(LibraryManager.library, {
    CarTwinCinema__sig: 'vffii',
    CarTwinCinema: function (time, duration, shot, playing) {
        var host = Module['carTwinInput'];
        if (host && host.live()) {
            host.emit('car-cinema', {
                'time': time, 'duration': duration, 'shot': shot, 'playing': !!playing
            });
        }
    },
    CarTwinGlint__sig: 'vffi',
    CarTwinGlint: function (time, duration, playing) {
        var host = Module['carTwinInput'];
        if (host && host.live()) {
            host.emit('car-glint', {
                'time': time, 'duration': duration, 'playing': !!playing
            });
        }
    },
    CarTwinCinemaRender__sig: 'viiiiiiiifiiiiifff',
    CarTwinCinemaRender: function (tier, frameCount, grade, qualityAA, dither, resolve, passes, format, ev,
                                   mirrorTower, mirrorWidth, mirrorHeight, mirrorCount,
                                   closeFocus, focusStart, focusEnd, focusRadius) {
        var host = Module['carTwinInput'];
        if (host && host.live()) {
            host.emit('car-cinema-render', {
                'tier': tier, 'frameCount': frameCount, 'grade': !!grade, 'qualityAA': !!qualityAA,
                'dither': !!dither, 'resolve': !!resolve, 'passes': passes, 'format': format, 'ev': ev,
                'mirrorTower': !!mirrorTower, 'mirrorWidth': mirrorWidth,
                'mirrorHeight': mirrorHeight, 'mirrorCount': mirrorCount,
                'closeFocus': !!closeFocus, 'focusStart': focusStart,
                'focusEnd': focusEnd, 'focusRadius': focusRadius
            });
        }
    }
});
