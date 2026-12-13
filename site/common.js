
  // 主题管理系统
  class ThemeManager {
    constructor() {
      this.darkModeQuery = window.matchMedia('(prefers-color-scheme: dark)');
      this.currentTheme = this.getInitialTheme();
      this.init();
    }

    getInitialTheme() {
      const savedTheme = localStorage.getItem('theme');
      if (savedTheme && (savedTheme === 'light' || savedTheme === 'dark')) {
        return savedTheme;
      }
      return this.darkModeQuery.matches ? 'dark' : 'light';
    }

    init() {
      this.applyTheme(this.currentTheme);

      // 监听系统主题变化
      this.darkModeQuery.addListener((e) => {
        if (!localStorage.getItem('theme')) {
          const newTheme = e.matches ? 'dark' : 'light';
          this.applyTheme(newTheme);
        }
      });
    }

    applyTheme(theme) {
      this.currentTheme = theme;
      window.theme = theme;
      document.documentElement.setAttribute('data-theme', theme);
      document.body.setAttribute('data-theme', theme);
      this.updateThemeIcon(theme);
    }

    updateThemeIcon(theme) {
      const moonIcon = document.querySelector('.moon');
      const sunIcon = document.querySelector('.sun');
      if (moonIcon && sunIcon) {
        if (theme === 'dark') {
          moonIcon.style.opacity = 0;
          sunIcon.style.opacity = 1;
        } else {
          moonIcon.style.opacity = 1;
          sunIcon.style.opacity = 0;
        }
      }
    }

    toggleTheme() {
      const newTheme = this.currentTheme === 'light' ? 'dark' : 'light';
      this.applyTheme(newTheme);
      localStorage.setItem('theme', newTheme);
    }

    clearThemePreference() {
      localStorage.removeItem('theme');
      const systemTheme = this.darkModeQuery.matches ? 'dark' : 'light';
      this.applyTheme(systemTheme);
    }
  }

  window.themeManager = new ThemeManager();

  // 事件监听
  document.addEventListener('DOMContentLoaded', () => {
    renderFriendLinks();
    const themeToggle = document.getElementById('theme-toggle');
    if (themeToggle) {
      themeToggle.addEventListener('click', (e) => {
        e.preventDefault();
        if (window.themeManager) {
          window.themeManager.toggleTheme();
        }
      });

      themeToggle.addEventListener('dblclick', () => {
        if (window.themeManager) {
          window.themeManager.clearThemePreference();
        }
      });
    }

    const progressBar = document.getElementById('progress-bar');
    if (progressBar) {
      window.addEventListener('scroll', () => {
        const windowHeight = document.documentElement.scrollHeight - window.innerHeight;
        const scrolled = (window.scrollY / windowHeight) * 100;
        progressBar.style.width = scrolled + '%';
      });
    }

    // 立即应用主题
    if (window.themeManager) {
      window.themeManager.applyTheme(window.themeManager.currentTheme);
    }
  });

  window.addEventListener('load', () => {
    clearLoadingState();
    renderFriendLinks();
    if (window.themeManager) {
      window.themeManager.applyTheme(window.themeManager.currentTheme);
    }
  });

  function clearLoadingState() {
    // Static pages already contain the article; there is no loading overlay.
  }

  function iconSvg(path) {
    return `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="${path}" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path></svg>`;
  }

  function labelExistingSocialLinks(social) {
    const labels = [
      { test: href => href.includes('github.com/xcouturecc'), label: 'GitHub' },
      { test: href => href.startsWith('mailto:'), label: 'Email' },
      { test: href => href.includes('run.xcouture.cc'), label: '跑步记录' },
      { test: href => href.includes('blog.xcouture.cc'), label: '博客首页' }
    ];

    Array.from(social.querySelectorAll('a[href]')).forEach((anchor) => {
      if (anchor.hasAttribute('aria-label')) return;
      const href = anchor.href || anchor.getAttribute('href') || '';
      const match = labels.find(({ test }) => test(href));
      if (!match) return;
      anchor.title = match.label;
      anchor.setAttribute('aria-label', match.label);
      if (anchor.target === '_blank') {
        anchor.rel = 'noopener noreferrer';
      }
    });
  }

  function renderFriendLinks() {
    const social = document.querySelector('#user .social');
    if (!social) return;
    labelExistingSocialLinks(social);
  }


addEventListener('pageshow', event => {
  if (event.persisted) themeManager.applyTheme(themeManager.getInitialTheme());
});
