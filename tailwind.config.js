/** Tailwind 构建期配置：替代原来的 407KB 浏览器运行时（tailwind.min.js）。 */
module.exports = {
    content: ['./www/index.html', './www/*.js'],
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
};
