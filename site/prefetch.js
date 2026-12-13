// Only fetch article HTML after deliberate interest, at most twice per list.
(() => {
  const seen = new Set();
  let timer;
  function warm(link) {
    const net = navigator.connection;
    if (document.hidden || net?.saveData || /2g/.test(net?.effectiveType) ||
        seen.size >= 2 || seen.has(link.href) || link.origin !== location.origin ||
        !/^\/posts\/\d+\/$/.test(link.pathname)) return;
    seen.add(link.href);
    if (HTMLScriptElement.supports?.('speculationrules')) {
      const rules = document.createElement('script');
      rules.type = 'speculationrules';
      rules.textContent = JSON.stringify({prefetch:[{source:'list', urls:[link.href]}]});
      document.head.append(rules);
      return;
    }
    const hint = document.createElement('link');
    hint.rel = 'prefetch';
    hint.href = link.href;
    document.head.append(hint);
  }
  document.addEventListener('pointerover', event => {
    const link = event.target.closest('a[href]');
    if (!link || event.pointerType !== 'mouse' || link.contains(event.relatedTarget)) return;
    clearTimeout(timer);
    timer = setTimeout(() => warm(link), 140);
    link.addEventListener('pointerleave', () => clearTimeout(timer), {once:true});
  });
  document.addEventListener('pointerdown', event => {
    const link = event.target.closest('a[href]');
    if (link && event.pointerType === 'touch') warm(link);
  }, {passive:true});
})();
