// 存档编码模块：把存档 payload 从明文 JSON 转为不可直接阅读的编码格式
// 格式：CVZ1.<base64>.<fnv1a校验和>
// - XOR 混淆（固定密钥）+ Base64：存档不再以明文出现在 localStorage / 原生 Preferences / 导出文件里
// - FNV-1a 32 位校验和：被随手篡改的存档会在读档时被拒绝
// - 兼容旧档：不带 CVZ1. 前缀的内容按旧版明文 JSON 原样返回，读档后下一次保存自动转为新格式
// 注意：这是防误读/防随手改的混淆编码，不是密码学意义上的加密
(function () {
    'use strict';

    var MAGIC = 'CVZ1.';
    var SECRET = 'CookieVsZombies-save-v1';

    function fnv1a(bytes) {
        var h = 0x811c9dc5 >>> 0;
        for (var i = 0; i < bytes.length; i++) {
            h ^= bytes[i];
            h = Math.imul(h, 0x01000193) >>> 0;
        }
        var out = h.toString(16);
        while (out.length < 8) out = '0' + out;
        return out;
    }

    function xorBytes(bytes) {
        var out = new Uint8Array(bytes.length);
        for (var i = 0; i < bytes.length; i++) {
            out[i] = bytes[i] ^ (SECRET.charCodeAt(i % SECRET.length) & 0xff);
        }
        return out;
    }

    function bytesToBinaryString(bytes) {
        var out = '';
        var chunk = 0x8000;
        for (var i = 0; i < bytes.length; i += chunk) {
            out += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
        }
        return out;
    }

    function encodeSavePayload(jsonString) {
        var bytes = new TextEncoder().encode(jsonString);
        var sum = fnv1a(bytes);
        var encoded = btoa(bytesToBinaryString(xorBytes(bytes)));
        return MAGIC + encoded + '.' + sum;
    }

    function decodeSavePayload(raw) {
        if (typeof raw !== 'string' || !raw) return null;
        if (raw.lastIndexOf(MAGIC, 0) !== 0) return raw; // 旧版明文存档：透传
        var rest = raw.slice(MAGIC.length);
        var dot = rest.lastIndexOf('.');
        if (dot < 1) return null;
        var b64 = rest.slice(0, dot);
        var sum = rest.slice(dot + 1);
        var bin;
        try { bin = atob(b64); } catch (e) { return null; }
        var bytes = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        bytes = xorBytes(bytes);
        if (fnv1a(bytes) !== sum) return null; // 校验失败视为无效存档
        try { return new TextDecoder().decode(bytes); } catch (e) { return null; }
    }

    window.encodeSavePayload = encodeSavePayload;
    window.decodeSavePayload = decodeSavePayload;
})();
