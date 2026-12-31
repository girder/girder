import js from '@eslint/js';
import girder from '@girder/eslint-config';
import skipFormatting from '@vue/eslint-config-prettier/skip-formatting';
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript';
import pluginVue from 'eslint-plugin-vue';
import { globalIgnores } from 'eslint/config';
import globals from 'globals';

export default defineConfigWithVueTs(
    globalIgnores([
        '**/dist/',
        '**/dist-lib/',
        '**/node_modules/',
        '**/build/',
        '.tox/',
        '**/__pycache__/',
        '**/playwright-report'
    ]),
    ...girder,
    pluginVue.configs['flat/essential'],
    js.configs.recommended,
    // The TypeScript parser and the core rules that TypeScript makes
    // redundant, without typescript-eslint's recommended rules.
    vueTsConfigs.base,
    vueTsConfigs.eslintRecommended,
    skipFormatting,
    {
        name: 'girder/root',
        linterOptions: {
            // Stale eslint-disable comments are not reported.
            reportUnusedDisableDirectives: 'off'
        },
        rules: {
            'promise/no-native': 'off'
        },
        settings: {
            'import-x/ignore': [
                'node_modules'
            ]
        }
    },
    {
        name: 'girder/root/typescript',
        files: ['**/*.ts', '**/*.mts', '**/*.cts', '**/*.tsx', '**/*.vue'],
        rules: {
            // As in @vue/eslint-config-typescript 13: the TypeScript rule
            // replaces the core one, and only warns.
            'no-unused-vars': 'off',
            '@typescript-eslint/no-unused-vars': 'warn'
        }
    },
    {
        name: 'girder/root/web-client',
        files: [
            'girder/web/**',
            'plugins/*/plugin_tests/**',
            'plugins/**/web_client/**'
        ],
        languageOptions: {
            globals: {
                ...globals.jasmine,
                ...globals.jquery,
                Backbone: 'writable',
                _: 'writable',
                girderTest: 'writable',
                girder: 'writable',
                moment: 'writable'
            }
        }
    }
);
