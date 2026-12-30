# Vendored Bootstrap 3.4.1

These files are copied from the `bootstrap@3.4.1` npm package
(https://github.com/twbs/bootstrap), which is MIT licensed; see `LICENSE`.

Bootstrap 3 is no longer maintained upstream, and npm audit reports advisories
against every 3.x release. Girder deliberately stays on Bootstrap 3 for the
look of its client, so the parts it uses are vendored here instead of being
pulled from npm.

Contents:

- `css/bootstrap.css`: `dist/css/bootstrap.css`, with only the trailing
  `sourceMappingURL` comment removed.
- `fonts/`: `dist/fonts/` (the Glyphicons Halflings font referenced by the CSS).
- `js/`: the subset of the unminified `js/` plugins that Girder imports
  (transition, alert, dropdown, tooltip, popover, tab, collapse, modal).
  Each file is unmodified and relies on the jQuery global that the Vite
  configuration injects.

These files are excluded from Girder's lint configuration.
