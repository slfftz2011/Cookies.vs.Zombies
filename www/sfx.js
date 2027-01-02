// 音效与背景音乐模块：全部用 Web Audio 合成，不引入任何外部音频文件（兼容 CSP）
// - playSfx(name)：播放一次性音效（click/buy/levelup/error/eventGood/eventBad）
// - setMusicOn(on)：开关背景音乐（简单的五声音阶琶音循环）
// - ensureAudioContext()：在用户首次交互时创建/恢复 AudioContext（浏览器自动播放策略）
// 音效/音乐开关由 gameState.soundOn / gameState.musicOn 控制，随存档持久化
(function () {
    'use strict';

    var audioCtx = null, sfxBus = null, musicBus = null;
    var musicTimer = null, musicStep = 0;

    function ensureContext() {
        if (audioCtx) {
            if (audioCtx.state === 'suspended') { try { audioCtx.resume(); } catch (e) { /* 忽略 */ } }
            return audioCtx;
        }
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        try { audioCtx = new AC(); } catch (e) { return null; }
        sfxBus = audioCtx.createGain(); sfxBus.gain.value = 0.5; sfxBus.connect(audioCtx.destination);
        musicBus = audioCtx.createGain(); musicBus.gain.value = 0.16; musicBus.connect(audioCtx.destination);
        return audioCtx;
    }

    function tone(freq, dur, opts) {
        if (!audioCtx) return;
        opts = opts || {};
        var t0 = audioCtx.currentTime + (opts.delay || 0);
        var osc = audioCtx.createOscillator();
        var g = audioCtx.createGain();
        osc.type = opts.type || 'sine';
        osc.frequency.setValueAtTime(freq, t0);
        if (opts.slideTo) osc.frequency.exponentialRampToValueAtTime(opts.slideTo, t0 + dur);
        var vol = opts.vol || 0.2;
        g.gain.setValueAtTime(0.0001, t0);
        g.gain.exponentialRampToValueAtTime(vol, t0 + (opts.attack || 0.01));
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
        osc.connect(g); g.connect(opts.bus || sfxBus);
        osc.start(t0); osc.stop(t0 + dur + 0.05);
    }

    var SFX = {
        click: function () { tone(880, 0.09, { type: 'triangle', vol: 0.22, slideTo: 1320 }); },
        buy: function () { tone(660, 0.08, { type: 'triangle', vol: 0.2 }); tone(990, 0.1, { type: 'triangle', vol: 0.18, delay: 0.07 }); },
        levelup: function () { [523.25, 659.25, 783.99, 1046.5].forEach(function (f, i) { tone(f, 0.16, { type: 'triangle', vol: 0.22, delay: i * 0.09 }); }); },
        error: function () { tone(220, 0.18, { type: 'sawtooth', vol: 0.15, slideTo: 160 }); },
        eventGood: function () { [659.25, 880, 1174.66].forEach(function (f, i) { tone(f, 0.22, { type: 'sine', vol: 0.2, delay: i * 0.1 }); }); },
        eventBad: function () { tone(392, 0.3, { type: 'sawtooth', vol: 0.13, slideTo: 196 }); tone(233, 0.35, { type: 'sawtooth', vol: 0.1, delay: 0.12, slideTo: 155 }); }
    };

    // C 大调五声音阶琶音（烘焙世界的柔和氛围）
    var MUSIC_SCALE = [261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33, 659.25];
    var PATTERN = [0, 2, 4, 7, 4, 2, 5, 3, 0, 2, 4, 6, 7, 4, 2, 1];

    function musicTick() {
        var idx = PATTERN[musicStep % PATTERN.length];
        var f = MUSIC_SCALE[idx];
        tone(f, 1.6, { type: 'sine', vol: 0.5, attack: 0.25, bus: musicBus });
        if (musicStep % 4 === 0) tone(f / 2, 2.2, { type: 'triangle', vol: 0.3, attack: 0.3, bus: musicBus });
        musicStep++;
    }
    function startMusic() { if (musicTimer) return; musicTimer = setInterval(musicTick, 1600); musicTick(); }
    function stopMusic() { if (musicTimer) { clearInterval(musicTimer); musicTimer = null; } }

    window.playSfx = function (name) {
        if (typeof gameState === 'undefined' || !gameState.soundOn) return;
        if (!ensureContext()) return;
        (SFX[name] || function () {})();
    };

    window.setMusicOn = function (on) {
        if (!ensureContext()) return;
        if (on) startMusic(); else stopMusic();
    };

    window.ensureAudioContext = ensureContext;
})();
