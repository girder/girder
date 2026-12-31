import backbone from 'eslint-plugin-backbone';
import importX from 'eslint-plugin-import-x';
import { defaultFilePatterns, neostandard, plugins } from 'neostandard';

// The files Girder's own rules apply to: the JavaScript and TypeScript files
// that neostandard lints, plus Vue single-file components.
const files = [...defaultFilePatterns.all, '**/*.vue'];

export default [
    // semistandard's successor: standard's rules with semicolons required.
    // With ts enabled, standard's rules also apply to TypeScript files (with
    // the typescript-eslint equivalents of rules that have them); it does not
    // add typescript-eslint's recommended rules.
    ...neostandard({ semi: true, env: ['browser'], ts: true }),
    {
        name: 'girder/rules',
        files,
        plugins: {
            // The plugins neostandard already defines are reused from it, so
            // that the same instance is registered everywhere.
            '@stylistic': plugins['@stylistic'],
            n: plugins.n,
            promise: plugins.promise,
            backbone,
            // eslint-plugin-import-x is registered under the "import" name so
            // that rule names and existing eslint-disable comments are
            // unchanged from the eslint-plugin-import based configuration.
            import: importX
        },
        rules: {
            '@stylistic/arrow-parens': 'error',
            eqeqeq: ['error',
                'always', { null: 'always' }
            ],
            'for-direction': 'error',
            'getter-return': 'error',
            '@stylistic/indent': ['error', 4, {
                SwitchCase: 1
            }],
            '@stylistic/multiline-ternary': [
                'error',
                'always-multiline'
            ],
            'no-alert': 'error',
            '@stylistic/no-multi-spaces': ['error', {
                exceptions: {
                    VariableDeclarator: true,
                    ImportDeclaration: true
                }
            }],
            'no-throw-literal': 'off', // This would be desirable, but interferes with use in Promise.then
            'no-var': 'off',
            'object-shorthand': 'off',
            'one-var': 'off',
            '@stylistic/quotes': ['error', 'single', {
                avoidEscape: true,
                allowTemplateLiterals: 'always'
            }],
            '@stylistic/space-before-function-paren': ['error', {
                anonymous: 'always',
                named: 'never'
            }],
            '@stylistic/switch-colon-spacing': 'error',
            'backbone/collection-model': 'error',
            'backbone/defaults-on-top': ['error', ['resourceName', 'url', 'urlRoot']],
            'backbone/event-scope': 'off',
            'backbone/events-on-top': ['error', ['tagName', 'className']],
            'backbone/events-sort': 'off',
            'backbone/initialize-on-top': ['error', {
                View: ['tagName', 'className', 'events'],
                Model: ['resourceName', 'url', 'urlRoot', 'defaults'],
                Collection: ['model', 'resourceName', 'url']
            }],
            'backbone/model-defaults': 'off',
            'backbone/no-changed-set': 'error',
            'backbone/no-collection-models': 'error',
            'backbone/no-constructor': 'error',
            'backbone/no-el-assign': 'error',
            'backbone/no-model-attributes': 'error',
            'backbone/no-native-jquery': 'off',
            'backbone/no-silent': 'error',
            'backbone/no-view-collection-models': 'error',
            'backbone/no-view-model-attributes': 'error',
            'backbone/no-view-onoff-binding': 'off',
            'backbone/no-view-qualified-jquery': 'error',
            'backbone/render-return': 'error',
            // The import rules of eslint-config-standard 17, which neostandard
            // no longer includes.
            'import/export': 'error',
            'import/first': 'error',
            'import/no-absolute-path': ['error', { esmodule: true, commonjs: true, amd: false }],
            'import/no-duplicates': 'error',
            'import/no-named-default': 'error',
            'import/no-webpack-loader-syntax': 'error',
            'import/exports-last': 'error',
            'import/named': 'error',
            'import/order': ['error', {
                groups: ['builtin', 'external', ['internal', 'parent', 'sibling', 'index']],
                'newlines-between': 'always-and-inside-groups'
            }],
            'n/no-deprecated-api': 'off',
            'promise/always-return': 'error',
            'promise/no-native': 'error',
            'promise/no-nesting': 'error',
            'promise/no-return-in-finally': 'error',
            'promise/no-return-wrap': 'error'
        },
        settings: {
            backbone: {
                Collection: [
                    'Collection'
                ],
                Model: [
                    'Model',
                    'AccessControlledModel'
                ],
                View: [
                    'View',
                    'MetadatumEditWidget'
                ]
            },
            'import-x/internal-regex': '^@scope/'
        }
    }
];
