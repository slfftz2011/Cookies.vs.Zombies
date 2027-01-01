// 应用元信息：发布新版本时 APP_VERSION 需与 package.json 的 version 同步
const APP_NAME = 'Cookies vs Zombies';
const APP_VERSION = '1.1.0';
const APP_REPO = 'slfftz2011/Cookies.vs.Zombies';
const APP_REPO_URL = `https://github.com/${APP_REPO}`;
const APP_RELEASES_URL = `${APP_REPO_URL}/releases/latest`;
const APP_ISSUES_URL = `${APP_REPO_URL}/issues`;
const APP_LICENSE = 'MIT';

tailwind.config = {
    theme: {
        extend: {
            colors: {
                cookie: { light: '#f8e1b5', DEFAULT: '#d4a76a', dark: '#b3884f', darker: '#8b6b3f' },
                accent: { DEFAULT: '#f97316', dark: '#ea580c' },
                reputation: { DEFAULT: '#8b5cf6', dark: '#7c3aed' },
                shop: { DEFAULT: '#4ade80', dark: '#22c55e' },
                inventory: { DEFAULT: '#60a5fa', dark: '#3b82f6' },
                chat: { DEFAULT: '#1e293b', light: '#334155' }
            },
            fontFamily: { game: ['"Comic Sans MS"', '"Marker Felt"', 'sans-serif'] }
        }
    }
}