/** Public feature registry. Each module owns its state; startup order is explicit. */
window.ReaderApp = {
 token: window.__READER_TOKEN__,
 installers: Object.create(null),
 define(name, create) {
  if (Object.hasOwn(this, name)) throw Error('Duplicate feature: ' + name);
  this[name] = create(this);
 }
};
delete window.__READER_TOKEN__;
