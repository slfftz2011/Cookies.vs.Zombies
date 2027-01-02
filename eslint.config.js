// ESLint 9 扁平配置：仓库是“无打包、全局脚本按顺序加载”的结构，
// 所以关闭 no-undef（跨文件函数无法静态解析），重点拦截重复声明、语法性错误与无用变量。
const globals = require('globals');

module.exports = [
    {
        ignores: ['node_modules/**', 'tests/**', 'www/tailwind.build.css']
    },
    {
        files: ['www/*.js', 'tailwind.config.js'],
        languageOptions: {
            ecmaVersion: 2022,
            sourceType: 'script',
            globals: {
                ...globals.browser,
                ...globals.node
            }
        },
        rules: {
            // 跨文件全局脚本：跨文件函数/常量无法静态判定“未使用”，这两条在 www/ 下关闭
            'no-undef': 'off',
            'no-unused-vars': 'off',
            'no-redeclare': 'error',
            'no-dupe-keys': 'error',
            'no-dupe-args': 'error',
            'no-duplicate-case': 'error',
            'no-unreachable': 'error',
            'no-constant-condition': 'warn',
            'no-empty': ['warn', { allowEmptyCatch: true }],
            'no-fallthrough': 'warn',
            'no-self-assign': 'warn',
            'no-cond-assign': ['warn', 'except-parens'],
            'no-prototype-builtins': 'off',
            'valid-typeof': 'error'
        }
    }
];
