mergeInto(LibraryManager.library, {
    CarTwinReady: function (apiPtr, buildPtr) {
        var previous = Module['carTwinInput'];
        if (previous) previous.dispose();
        var canvas = Module['canvas'];
        var canvasId = canvas.id;
        var api = UTF8ToString(apiPtr);
        var buildId = UTF8ToString(buildPtr);
        var state = { x: 0, y: 0, zoom: 0, id: null, lastX: 0, lastY: 0 };
        Module['carTwinInput'] = state;
        state.live = function () {
            return !state.closed && Module['carTwinInput'] === state &&
                Module['canvas'] === canvas && canvas.id === canvasId && canvas.isConnected !== false;
        };
        state.emit = function (name, detail) {
            if (!state.live()) return;
            detail['canvasId'] = canvasId;
            window.dispatchEvent(new CustomEvent(name, { detail: detail }));
        };
        state.watchDevice = function () {
            var gpu = Module['WebGPU'];
            var device = gpu && gpu['device'];
            if (!device || state.device === device || !device['lost']) return;
            state.device = device;
            function lost(info) {
                if (!state.live() || state.device !== device ||
                    (Module['WebGPU'] && Module['WebGPU']['device'] !== device)) return;
                state.emit('car-device-lost', {
                    'reason': info && info.reason || 'unknown',
                    'message': info && info.message || ''
                });
                state.dispose();
            }
            device['lost'].then(lost, lost);
        };
        state.cancelCapture = function () {
            var job = state.capture;
            if (!job) return;
            state.capture = null;
            clearTimeout(job.timer);
            if (job.output) {
                job.output.width = job.output.height = 0;
                job.output = null;
            }
        };
        state.finishCapture = function (job, blob, error) {
            if (state.capture !== job) return;
            state.cancelCapture();
            if (!state.live() || !state.presenting) return;
            if (canvas.width !== job.w || canvas.height !== job.h) {
                blob = null;
                error = 'Canvas resized during capture';
            }
            state.emit('car-capture', {
                'requestId': job.id, 'blob': blob, 'width': job.w, 'height': job.h,
                'error': error || ''
            });
        };
        function down(e) {
            if (state.id !== null || e.button !== 0) return;
            state.id = e.pointerId;
            state.lastX = e.clientX;
            state.lastY = e.clientY;
            if (canvas.setPointerCapture) canvas.setPointerCapture(e.pointerId);
        }
        function move(e) {
            if (e.pointerId !== state.id) return;
            state.x += e.clientX - state.lastX;
            state.y += e.clientY - state.lastY;
            state.lastX = e.clientX;
            state.lastY = e.clientY;
        }
        function up(e) {
            if (state.id === e.pointerId) state.id = null;
        }
        function wheel(e) {
            e.preventDefault();
            state.zoom += e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 320 : 1);
        }
        canvas.addEventListener('pointerdown', down);
        canvas.addEventListener('pointermove', move);
        canvas.addEventListener('pointerup', up);
        canvas.addEventListener('pointercancel', up);
        canvas.addEventListener('lostpointercapture', up);
        canvas.addEventListener('wheel', wheel, { passive: false });
        state.dispose = function () {
            if (state.closed) return;
            state.closed = true;
            state.cancelCapture();
            clearTimeout(state.readyTimer);
            state.device = null;
            if (Module['carTwinInput'] === state) Module['carTwinInput'] = null;
            canvas.removeEventListener('pointerdown', down);
            canvas.removeEventListener('pointermove', move);
            canvas.removeEventListener('pointerup', up);
            canvas.removeEventListener('pointercancel', up);
            canvas.removeEventListener('lostpointercapture', up);
            canvas.removeEventListener('wheel', wheel);
        };
        state.watchDevice();
        // Defer SendMessage until control has returned to the loader.
        state.readyTimer = setTimeout(function () {
            state.emit('car-ready', { 'api': api, 'buildId': buildId });
        }, 0);
    },

    CarTwinInput: function (yaw, pitch, zoom) {
        var s = Module['carTwinInput'];
        HEAPF32[yaw >> 2] = s ? s.x : 0;
        HEAPF32[pitch >> 2] = s ? s.y : 0;
        HEAPF32[zoom >> 2] = s ? s.zoom : 0;
        if (s) s.x = s.y = s.zoom = 0;
    },

    CarTwinApplied: function (id, seq, speed) {
        var s = Module['carTwinInput'];
        if (s) s.emit('car-applied', { 'vehicleId': UTF8ToString(id), 'seq': seq, 'speed': speed });
    },

    CarTwinPresentation: function (active) {
        var s = Module['carTwinInput'];
        if (!s) return;
        s.presenting = !!active;
        if (!active) s.cancelCapture();
        s.emit('car-presentation', { 'active': !!active });
    },

    CarTwinCaptureBegin: function (id, widthPtr, heightPtr) {
        var s = Module['carTwinInput'];
        if (!s || !s.live() || !s.presenting || !Number.isSafeInteger(id) || id < 1 ||
            (s.capture && s.capture.id === id)) return 0;
        s.cancelCapture();
        var canvas = Module['canvas'];
        var job = { id: id, w: canvas.width, h: canvas.height };
        s.capture = job;
        HEAP32[widthPtr >> 2] = job.w;
        HEAP32[heightPtr >> 2] = job.h;
        job.timer = setTimeout(function () {
            s.finishCapture(job, null, 'Capture timed out');
        }, 9000);
        return 1;
    },

    CarTwinCaptureCancel: function () {
        var s = Module['carTwinInput'];
        if (s) s.cancelCapture();
    },

    CarTwinCapture: function (id, ptr, length, pitch, bgra, errorPtr) {
        var s = Module['carTwinInput'];
        var job = s && s.capture;
        if (!job || job.id !== id || !s.live() || job.output) return;
        var w = job.w, h = job.h;
        if (!ptr || pitch < w * 4 || length !== pitch * h) {
            s.finishCapture(job, null, errorPtr ? UTF8ToString(errorPtr) : 'Readback failed');
            return;
        }
        try {
            // Never acquire a second context on the engine canvas. Copy raw sRGB
            // rows before returning to WASM; browser PNG encoding is asynchronous.
            var output = document.createElement('canvas');
            job.output = output;
            output.width = w;
            output.height = h;
            var context = output.getContext('2d', { alpha: false });
            var image = context.createImageData(w, h);
            var rgba = image.data;
            for (var y = 0; y < h; ++y) {
                // URP's render-to-texture projection uses Unity's bottom-left origin.
                var row = ptr + (h - 1 - y) * pitch;
                rgba.set(HEAPU8.subarray(row, row + w * 4), y * w * 4);
            }
            // The final scene is opaque. Post effects may use alpha as scratch data.
            for (var i = 0; i < rgba.length; i += 4) {
                if (bgra) {
                    var blue = rgba[i];
                    rgba[i] = rgba[i + 2];
                    rgba[i + 2] = blue;
                }
                rgba[i + 3] = 255;
            }
            context.putImageData(image, 0, 0);
            output.toBlob(function (blob) {
                s.finishCapture(job, blob, blob ? '' : 'PNG encoding failed');
            }, 'image/png');
        } catch (error) {
            s.finishCapture(job, null, 'PNG encoding failed');
        }
    },

    CarTwinQuality: function (json) {
        var s = Module['carTwinInput'];
        if (s) s.emit('car-quality', JSON.parse(UTF8ToString(json)));
    },

    CarTwinOptics: function (phase, shadows, planar, power, beams, facilities) {
        var s = Module['carTwinInput'];
        if(s && s.live()) s.emit('car-helios',{'phase':phase,'shadows':shadows,'planar':!!planar,'power':power,'beams':beams,'facilities':!!facilities});
    },

    CarTwinMetrics: function (fps, width, height, apiPtr, frameCount, samples, count, p95, p99, slow, mean, instances, draws) {
        var s = Module['carTwinInput'];
        if (!s || !s.live()) return;
        s.watchDevice();
        var canvas = Module['canvas'];
        s.emit('car-metrics', {
            'fps': fps, 'api': UTF8ToString(apiPtr), 'width': width, 'height': height,
            'bufferWidth': canvas.width, 'bufferHeight': canvas.height, 'frameCount': frameCount,
            'frameTimesMs': Array.from(HEAPF32.subarray(samples>>>2,(samples>>>2)+count)),
            'frameP95':p95,'frameP99':p99,'slowFrames':slow,'frameMean':mean,
            'drawInstances':instances,'drawCalls':draws
        });
    },

    CarTwinOpening: function (active,time,speed,shot,sweep) {
        var s = Module['carTwinInput'];
        if (s && s.live()) s.emit('car-awake',{
            'active':!!active,'time':time,'speed':speed,'shot':shot,'sweep':sweep
        });
    },

    CarTwinRepair: function (json) {
        var s=Module['carTwinInput'];
        if(s && s.live())s.emit('car-repair',JSON.parse(UTF8ToString(json)));
    },

    CarTwinPV: function (json) {
        var s = Module['carTwinInput'];
        if (s && s.live()) s.emit('car-pv',JSON.parse(UTF8ToString(json)));
    },

    CarTwinCourse: function (active,tour,aerial,metres,x,z,heading,speed) {
        var s = Module['carTwinInput'];
        if (s && s.live()) s.emit('car-field',{
            'field':!!active,'tour':!!tour,'aerial':!!aerial,'metres':metres,
            'x':x,'z':z,'heading':heading,'speed':speed
        });
    },

    CarTwinDispose: function () {
        var s = Module['carTwinInput'];
        if (s) s.dispose();
        Module['carTwinInput'] = null;
    }
});
