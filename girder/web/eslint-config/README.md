# @girder/eslint-config

This npm package contains a sharable ESLint flat config for use with Girder's
Backbone-based web clients and plugins.  It requires ESLint 9.22 or later
(ESLint 10 is supported) and Node.js 22.13 or later.

It is built on [neostandard](https://github.com/neostandard/neostandard)
(the successor of `eslint-config-standard` and `eslint-config-semistandard`)
with semicolons required, plus
[eslint-plugin-backbone](https://github.com/ilyavolodin/eslint-plugin-backbone)
and [eslint-plugin-import-x](https://github.com/un-ts/eslint-plugin-import-x).
The import rules are registered under the `import` name, so rule names such
as `import/order` and existing `eslint-disable import/first` comments are
unchanged from the `eslint-plugin-import` based configuration.

Versions 3.x of this package were an eslintrc-style config for ESLint 8.

## Usage
Depend on `@girder/eslint-config` and `eslint`:
```bash
npm install --save-dev @girder/eslint-config eslint
```
then include it
[in the project's `eslint.config.js`](https://eslint.org/docs/latest/use/configure/configuration-files):
```javascript
import girder from '@girder/eslint-config';

export default [
    ...girder
];
```
