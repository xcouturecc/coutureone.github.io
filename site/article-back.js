// Register before the arrow is parsed, even if the deferred runtime stalls.
document.addEventListener('click', event => {
  if (event.defaultPrevented || !event.target.closest?.('#post .back')) return;
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (history.length < 2 || !document.referrer) return;
  const previous = new URL(document.referrer);
  if (previous.origin === location.origin && (previous.pathname === '/' || /^\/(?:page\/\d+|posts\/\d+|archive|search|stats|tags\/[^/]+)\/$/.test(previous.pathname))) {
    event.preventDefault();
    history.back();
  }
});
