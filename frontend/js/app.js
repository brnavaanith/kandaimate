/**
 * KadaiMate - Main Application Logic & View Controller
 * Coordinates navigation, POS billing, data grids, modal workflows, and charts.
 */

const App = {
  currentView: 'landing', // 'landing', 'auth', or 'dashboard'
  currentDashboardTab: 'overview',
  currentAuthTab: 'login',
  currentUser: null,
  cart: [],
  products: [],
  categories: [],
  customers: [],
  weeklyChart: null,

  async init() {
    I18N.applyTranslations();
    this.setupEventListeners();
    VoiceAssistant.init();

    // Never store sensitive tokens in plaintext localStorage; purge any legacy key
    localStorage.removeItem('km_token');

    // Restore authenticated session securely from HttpOnly persistent cookie
    const storedUser = localStorage.getItem('km_user');
    if (storedUser) {
      try {
        this.currentUser = JSON.parse(storedUser);
      } catch (e) {
        this.currentUser = null;
      }
    }

    try {
      const user = await API.getProfile();
      this.currentUser = user;
      localStorage.setItem('km_user', JSON.stringify(user));
    } catch (err) {
      const errMsg = String(err && err.message ? err.message : '').toLowerCase();
      if (errMsg.includes('401') || errMsg.includes('unauthorized') || errMsg.includes('token') || errMsg.includes('session')) {
        localStorage.removeItem('km_user');
        this.currentUser = null;
      }
    }

    // Check if user has an ongoing session or wants dashboard directly
    const hash = window.location.hash.replace('#', '');
    if (hash.startsWith('reset-password')) {
      this.switchView('auth');
      const params = new URLSearchParams(window.location.hash.split('?')[1] || '');
      const token = params.get('token');
      this.showResetPasswordForm(token || '');
    } else if (hash === 'auth') {
      if (this.isAuthenticated()) {
        this.switchView('dashboard');
      } else {
        this.switchView('auth');
      }
    } else if (hash === 'dashboard' || hash.startsWith('dashboard/')) {
      if (this.isAuthenticated()) {
        this.switchView('dashboard');
        const tab = hash.split('/')[1];
        if (tab) this.switchDashboardTab(tab);
      } else {
        this.switchView('auth');
        this.showToast('Please sign in to access the dashboard.');
        this.showAuthAlert('Please sign in to access your dashboard.', 'error');
      }
    } else {
      this.switchView('landing');
    }

    // Initialize language select dropdown
    const langSelect = document.getElementById('global-lang-select');
    if (langSelect) {
      langSelect.value = I18N.currentLanguage;
      langSelect.addEventListener('change', (e) => {
        I18N.setLanguage(e.target.value);
        this.renderAll();
      });
    }

    this.checkBackendHealth();
    this.updateUserBadge();
    this.setupScrollReveals();
  },

  setupScrollReveals() {
    const targets = document.querySelectorAll('.feature-card, .lang-card, .section-header');
    if (!targets.length) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || !('IntersectionObserver' in window)) {
      targets.forEach(el => el.classList.add('revealed'));
      return;
    }
    const observer = new IntersectionObserver((entries, obs) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('revealed');
          obs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    targets.forEach((el, idx) => {
      el.classList.add('reveal-on-scroll');
      el.style.transitionDelay = `${(idx % 4) * 55}ms`;
      observer.observe(el);
    });
  },

  isAuthenticated() {
    return Boolean(this.currentUser);
  },

  async checkBackendHealth() {
    try {
      const health = await API.getHealth();
      const dot = document.querySelector('.hero-badge .dot');
      if (dot && health.status === 'online') {
        dot.style.background = '#27AE60';
      }
    } catch (e) {
      console.warn('Backend not yet reachable:', e);
    }
  },

  setupEventListeners() {
    // Nav items
    document.querySelectorAll('[data-route]').forEach(el => {
      el.addEventListener('click', (e) => {
        const route = el.getAttribute('data-route');
        if (route === 'dashboard') {
          if (this.isAuthenticated()) {
            this.switchView('dashboard');
          } else {
            this.switchView('auth');
            this.showToast('Please sign in to access your dashboard.');
          }
        } else if (route === 'auth') {
          this.switchView('auth');
        } else if (route === 'landing') {
          this.switchView('landing');
        } else if (route.startsWith('dashboard:')) {
          if (this.isAuthenticated()) {
            this.switchView('dashboard');
            this.switchDashboardTab(route.split(':')[1]);
          } else {
            this.switchView('auth');
            this.showToast('Please sign in to access your dashboard.');
          }
        }
      });
    });

    // POS Search filter
    const posSearch = document.getElementById('pos-search-input');
    if (posSearch) {
      posSearch.addEventListener('input', (e) => {
        this.filterPOSProducts(e.target.value);
      });
    }

    // POS Barcode quick submit
    posSearch?.addEventListener('keypress', async (e) => {
      if (e.key === 'Enter') {
        const val = posSearch.value.trim();
        try {
          const prod = await API.getProductByBarcode(val);
          if (prod) {
            this.addToCart(prod);
            posSearch.value = '';
          }
        } catch (err) {
          console.warn('Barcode not found:', val);
        }
      }
    });

    // Inventory Search
    const invSearch = document.getElementById('inv-search-input');
    if (invSearch) {
      invSearch.addEventListener('input', (e) => {
        this.loadInventory({ search: e.target.value });
      });
    }

    // Keyboard accessibility: Escape closes open modals or mobile navigation drawer
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        this.closeMobileSidebar();
        document.querySelectorAll('.modal-overlay.active').forEach(m => m.classList.remove('active'));
      }
    });
  },

  toggleMobileSidebar() {
    const sidebar = document.getElementById('dashboard-sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    const btn = document.getElementById('mobile-menu-btn');
    if (!sidebar) return;
    const isOpen = sidebar.classList.toggle('open');
    if (backdrop) backdrop.classList.toggle('active', isOpen);
    if (btn) btn.setAttribute('aria-expanded', String(isOpen));
  },

  closeMobileSidebar() {
    const sidebar = document.getElementById('dashboard-sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    const btn = document.getElementById('mobile-menu-btn');
    if (sidebar) sidebar.classList.remove('open');
    if (backdrop) backdrop.classList.remove('active');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  },

  switchView(viewName) {
    this.currentView = viewName;
    const landingEl = document.getElementById('landing-view');
    const authEl = document.getElementById('auth-view');
    const dashboardEl = document.getElementById('dashboard-view');

    if (viewName === 'dashboard') {
      if (!this.isAuthenticated()) {
        this.switchView('auth');
        this.showToast('Please sign in to access your store dashboard.');
        return;
      }
      if (landingEl) landingEl.style.display = 'none';
      if (authEl) authEl.style.display = 'none';
      if (dashboardEl) {
        dashboardEl.style.display = 'flex';
        dashboardEl.classList.remove('fade-in');
        void dashboardEl.offsetWidth;
        dashboardEl.classList.add('fade-in');
      }
      window.location.hash = 'dashboard/' + this.currentDashboardTab;
      this.updateUserBadge();
      this.refreshAllData();
    } else if (viewName === 'auth') {
      if (landingEl) landingEl.style.display = 'none';
      if (dashboardEl) dashboardEl.style.display = 'none';
      if (authEl) {
        authEl.style.display = 'flex';
        authEl.classList.remove('fade-in');
        void authEl.offsetWidth;
        authEl.classList.add('fade-in');
      }
      window.location.hash = 'auth';
    } else {
      if (landingEl) {
        landingEl.style.display = 'block';
        landingEl.classList.add('fade-in');
      }
      if (authEl) authEl.style.display = 'none';
      if (dashboardEl) dashboardEl.style.display = 'none';
      window.location.hash = '';
    }
  },

  showAuthAlert(message, type = 'error') {
    const alertBox = document.getElementById('auth-alert');
    if (alertBox) {
      alertBox.textContent = message;
      alertBox.className = `auth-alert ${type}`;
      alertBox.style.display = 'flex';
    }
  },

  clearAuthAlert() {
    const alertBox = document.getElementById('auth-alert');
    if (alertBox) {
      alertBox.textContent = '';
      alertBox.style.display = 'none';
    }
  },

  switchAuthTab(tab) {
    this.currentAuthTab = tab;
    this.clearAuthAlert();
    const loginForm = document.getElementById('auth-login-form');
    const registerForm = document.getElementById('auth-register-form');
    const forgotForm = document.getElementById('auth-forgot-form');
    const resetForm = document.getElementById('auth-reset-form');
    const tabLoginBtn = document.getElementById('tab-btn-login');
    const tabRegBtn = document.getElementById('tab-btn-register');

    if (loginForm) loginForm.style.display = tab === 'login' ? 'block' : 'none';
    if (registerForm) registerForm.style.display = tab === 'register' ? 'block' : 'none';
    if (forgotForm) forgotForm.style.display = tab === 'forgot' ? 'block' : 'none';
    if (resetForm) resetForm.style.display = tab === 'reset' ? 'block' : 'none';

    if (tab === 'login') {
      tabLoginBtn?.classList.add('active');
      tabRegBtn?.classList.remove('active');
      const loginPw = document.getElementById('login-password');
      if (loginPw) loginPw.value = '';
    } else if (tab === 'register') {
      tabLoginBtn?.classList.remove('active');
      tabRegBtn?.classList.add('active');
      const regPw = document.getElementById('reg-password');
      if (regPw) regPw.value = '';
      const regConfirmPw = document.getElementById('reg-confirm-password');
      if (regConfirmPw) regConfirmPw.value = '';
    } else {
      tabLoginBtn?.classList.remove('active');
      tabRegBtn?.classList.remove('active');
    }
  },

  showForgotPasswordForm() {
    this.switchAuthTab('forgot');
    const emailField = document.getElementById('forgot-email');
    if (emailField) {
      emailField.focus();
    }
  },

  showResetPasswordForm(token) {
    this.switchAuthTab('reset');
    const tokenInput = document.getElementById('reset-token-input');
    if (tokenInput) tokenInput.value = token;
    if (!token) {
      this.showAuthAlert('Password reset link is missing a valid security token.', 'error');
    }
  },

  async handleForgotPassword(e) {
    if (e) e.preventDefault();
    this.clearAuthAlert();
    const emailInput = document.getElementById('forgot-email');
    const email = emailInput ? emailInput.value.trim().toLowerCase() : '';
    const submitBtn = document.getElementById('forgot-submit-btn');

    if (!email) {
      this.showAuthAlert('Please enter your registered email address.', 'error');
      return;
    }

    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = 'Sending Link...';
    }

    try {
      const res = await API.forgotPassword(email);
      this.showAuthAlert(res.message || 'Password reset link sent! Please check your email.', 'success');
      this.showToast('Password reset link sent to your email.');
      if (emailInput) emailInput.value = '';
    } catch (err) {
      this.showAuthAlert(err.message || 'Failed to send password reset link.', 'error');
      this.showToast('Error: ' + err.message);
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Send Password Reset Link ➔';
      }
    }
  },

  async handleResetPassword(e) {
    if (e) e.preventDefault();
    this.clearAuthAlert();
    const tokenInput = document.getElementById('reset-token-input');
    const token = tokenInput ? tokenInput.value.trim() : '';
    const newPwInput = document.getElementById('new-password-input');
    const confirmPwInput = document.getElementById('confirm-new-password-input');
    const newPassword = newPwInput ? newPwInput.value : '';
    const confirmPassword = confirmPwInput ? confirmPwInput.value : '';
    const submitBtn = document.getElementById('reset-submit-btn');

    if (!token) {
      this.showAuthAlert('Invalid reset link: security token is missing.', 'error');
      return;
    }
    if (!newPassword || newPassword.length < 6) {
      this.showAuthAlert('Password must be at least 6 characters.', 'error');
      return;
    }
    if (newPassword !== confirmPassword) {
      this.showAuthAlert('New password and Confirm Password do not match.', 'error');
      return;
    }

    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = 'Updating Password...';
    }

    try {
      const res = await API.resetPassword(token, newPassword, confirmPassword);
      this.showAuthAlert(res.message || 'Password reset successful! Redirecting to login...', 'success');
      this.showToast('Password reset successful! Please sign in.');
      if (newPwInput) newPwInput.value = '';
      if (confirmPwInput) confirmPwInput.value = '';
      setTimeout(() => {
        this.switchAuthTab('login');
      }, 1500);
    } catch (err) {
      this.showAuthAlert(err.message || 'Failed to reset password.', 'error');
      this.showToast('Reset failed: ' + err.message);
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Save New Password & Sign In ➔';
      }
    }
  },

  async handleLogin(e) {
    if (e) e.preventDefault();
    this.clearAuthAlert();

    const usernameInput = document.getElementById('login-username');
    const passwordInput = document.getElementById('login-password');
    const submitBtn = document.getElementById('login-submit-btn');

    const username = usernameInput ? usernameInput.value.trim() : '';
    const password = passwordInput ? passwordInput.value : '';

    if (!username) {
      this.showAuthAlert('Please enter your email, username, or registered mobile number.', 'error');
      if (usernameInput) usernameInput.focus();
      return;
    }

    if (!password) {
      this.showAuthAlert('Please enter your password.', 'error');
      if (passwordInput) passwordInput.focus();
      return;
    }

    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.innerHTML = '<span class="spinner" style="display:inline-block; width:16px; height:16px; border:2px solid #fff; border-top-color:transparent; border-radius:50%; animation:spin 0.8s linear infinite; vertical-align:middle; margin-right:8px;"></span> Signing In...';
    }

    try {
      const res = await API.login(username, password);
      this.clearDashboardState();
      localStorage.removeItem('km_token');
      localStorage.setItem('km_user', JSON.stringify(res.user));
      this.currentUser = res.user;

      if (res.user.preferred_language) {
        I18N.setLanguage(res.user.preferred_language);
        const globalSelect = document.getElementById('global-lang-select');
        if (globalSelect) globalSelect.value = res.user.preferred_language;
      }

      this.clearAuthAlert();
      this.updateUserBadge();

      this.showToast(`Welcome back, ${res.user.owner_name || res.user.username}!`);
      this.switchView('dashboard');
    } catch (err) {
      const errMsg = err.message || 'Incorrect login credentials. Please check and try again.';
      this.showAuthAlert(errMsg, 'error');
      this.showToast('Sign in failed: ' + errMsg);
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Sign In to Dashboard ➔';
      }
    }
  },

  async handleRegister(e) {
    if (e) e.preventDefault();
    this.clearAuthAlert();
    const form = document.getElementById('auth-register-form');
    const payload = {
      owner_name: form.reg_owner_name.value.trim(),
      email: form.reg_email.value.trim().toLowerCase(),
      shop_name: form.reg_shop_name.value.trim() || 'My Kirana Store',
      phone: form.reg_phone.value.trim() || null,
      password: form.reg_password.value,
      confirm_password: form.reg_confirm_password.value,
      preferred_language: form.reg_language.value || 'en'
    };
    const submitBtn = document.getElementById('register-submit-btn');

    if (!payload.owner_name || payload.owner_name.length < 2) {
      this.showAuthAlert('Full name must be at least 2 characters.', 'error');
      return;
    }
    if (!payload.email || !payload.email.includes('@')) {
      this.showAuthAlert('Please enter a valid email address.', 'error');
      return;
    }
    if (!payload.password || payload.password.length < 6) {
      this.showAuthAlert('Password must be at least 6 characters.', 'error');
      return;
    }
    if (payload.password !== payload.confirm_password) {
      this.showAuthAlert('Password and Confirm Password do not match.', 'error');
      return;
    }

    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.innerHTML = '<span class="spinner" style="display:inline-block; width:16px; height:16px; border:2px solid #fff; border-top-color:transparent; border-radius:50%; animation:spin 0.8s linear infinite; vertical-align:middle; margin-right:8px;"></span> Creating Account...';
    }

    try {
      const res = await API.register(payload);
      this.clearDashboardState();
      localStorage.removeItem('km_token');
      localStorage.setItem('km_user', JSON.stringify(res.user));
      this.currentUser = res.user;

      if (res.user.preferred_language) {
        I18N.setLanguage(res.user.preferred_language);
      }

      // Pre-fill the login username field with the new email for future convenience
      const loginUserField = document.getElementById('login-username');
      if (loginUserField) {
        loginUserField.value = payload.email;
      }

      // Reset the registration form completely so stale passwords don't remain
      form.reset();
      this.clearAuthAlert();
      this.updateUserBadge();

      this.showToast(`Store registered! Welcome to KadaiMate, ${res.user.owner_name}.`);
      this.switchView('dashboard');
    } catch (err) {
      const errMsg = err.message || 'Registration failed. Please check your details.';
      this.showAuthAlert(errMsg, 'error');
      this.showToast('Registration failed: ' + errMsg);
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Create Store Account ➔';
      }
    }
  },

  clearDashboardState() {
    this.products = [];
    this.customers = [];
    this.cart = [];
    if (this.weeklyChart) {
      this.weeklyChart.destroy();
      this.weeklyChart = null;
    }

    const currencyIds = ['metric-today-revenue', 'metric-today-expenses', 'metric-est-profit', 'metric-outstanding-udhar'];
    currencyIds.forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        if (el._animFrame) cancelAnimationFrame(el._animFrame);
        el.textContent = '₹0.00';
      }
    });
    const countIds = ['metric-today-orders', 'metric-total-products', 'metric-low-stock'];
    countIds.forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        if (el._animFrame) cancelAnimationFrame(el._animFrame);
        el.textContent = '0';
      }
    });

    const clearIds = [
      'top-selling-tbody', 'pos-product-grid', 'inventory-table-body',
      'sales-history-tbody', 'expenses-table-body', 'khata-table-body'
    ];
    clearIds.forEach(id => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = '';
    });

    const custSelect = document.getElementById('pos-customer-select');
    if (custSelect) custSelect.innerHTML = '<option value="">Walk-in Customer</option>';

    const voiceReply = document.getElementById('voice-ai-reply');
    if (voiceReply) voiceReply.style.display = 'none';
    const voiceTrans = document.getElementById('voice-transcript');
    if (voiceTrans) voiceTrans.innerHTML = '';

    if (typeof this.renderCart === 'function') this.renderCart();
  },

  async handleLogout() {
    try {
      await API.logout();
    } catch (e) {
      console.warn('Logout request notice:', e);
    }
    localStorage.removeItem('km_token');
    localStorage.removeItem('km_user');
    this.currentUser = null;
    this.clearDashboardState();
    this.clearAuthAlert();

    const loginPw = document.getElementById('login-password');
    if (loginPw) loginPw.value = '';
    const regPw = document.getElementById('reg-password');
    if (regPw) regPw.value = '';

    this.updateUserBadge();
    this.showToast('Signed out successfully.');
    this.switchView('landing');
  },

  updateUserBadge() {
    const shopTitle = document.querySelector('.user-shop-title');
    const nameSub = document.querySelector('.user-name-sub');
    const avatar = document.querySelector('.user-avatar');

    if (this.currentUser) {
      if (shopTitle) shopTitle.textContent = this.currentUser.shop_name || 'Kirana Store';
      if (nameSub) nameSub.textContent = `${this.currentUser.owner_name} • Active`;
      if (avatar) avatar.textContent = (this.currentUser.owner_name || 'K')[0].toUpperCase();
    } else {
      if (shopTitle) shopTitle.textContent = 'Demo Kirana Store';
      if (nameSub) nameSub.textContent = 'Guest Session';
      if (avatar) avatar.textContent = 'K';
    }
  },

  togglePasswordVisibility(inputId) {
    const input = document.getElementById(inputId);
    if (input) {
      input.type = input.type === 'password' ? 'text' : 'password';
    }
  },

  switchDashboardTab(tabName) {
    this.currentDashboardTab = tabName;
    this.closeMobileSidebar();
    window.location.hash = 'dashboard/' + tabName;

    // Update active state in sidebar & mobile bottom nav
    document.querySelectorAll('.sidebar-nav .nav-item, .mobile-bottom-nav .mobile-nav-item').forEach(el => {
      if (el.getAttribute('data-tab') === tabName) {
        el.classList.add('active');
      } else {
        el.classList.remove('active');
      }
    });

    // Update tab visibility with smooth entrance
    document.querySelectorAll('.tab-content').forEach(el => {
      if (el.id === `tab-${tabName}`) {
        el.style.display = 'block';
        el.classList.remove('tab-enter');
        void el.offsetWidth;
        el.classList.add('tab-enter');
      } else {
        el.style.display = 'none';
      }
    });

    // Update title
    const titleEl = document.getElementById('topbar-page-title');
    const titleKey = {
      overview: 'navOverview',
      pos: 'navPOS',
      inventory: 'navInventory',
      sales: 'navSales',
      expenses: 'navExpenses',
      khata: 'navKhata',
      voice: 'navVoice'
    }[tabName];

    if (titleEl && titleKey) {
      titleEl.textContent = I18N.get(titleKey);
    }

    // Smooth scroll dashboard section to top on tab switch
    const mainContent = document.querySelector('.main-content');
    if (mainContent) {
      const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      mainContent.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
    }

    // Refresh specific tab data
    if (tabName === 'overview') this.loadOverviewMetrics();
    if (tabName === 'pos') this.loadPOSCatalog();
    if (tabName === 'inventory') this.loadInventory();
    if (tabName === 'sales') this.loadSalesHistory();
    if (tabName === 'expenses') this.loadExpenses();
    if (tabName === 'khata') this.loadCustomers();
  },

  refreshAllData() {
    this.loadOverviewMetrics();
    this.loadPOSCatalog();
    this.loadInventory();
    this.loadSalesHistory();
    this.loadExpenses();
    this.loadCustomers();
  },

  // =====================================================================
  // Overview Tab & Charts
  // =====================================================================
  animateMetricValue(el, targetVal, { prefix = '', decimals = 0 } = {}) {
    if (!el) return;
    const endVal = Number(targetVal) || 0;
    const formatVal = (v) => {
      const formatted = v.toLocaleString('en-IN', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals
      });
      return `${prefix}${formatted}`;
    };

    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || endVal === 0) {
      el.textContent = formatVal(endVal);
      return;
    }

    if (el._animFrame) cancelAnimationFrame(el._animFrame);
    const startVal = 0;
    const duration = 420;
    const startTime = performance.now();

    const step = (now) => {
      const elapsed = Math.min((now - startTime) / duration, 1);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      const current = startVal + (endVal - startVal) * eased;
      el.textContent = formatVal(decimals === 0 ? Math.round(current) : current);
      if (elapsed < 1) {
        el._animFrame = requestAnimationFrame(step);
      } else {
        el.textContent = formatVal(endVal);
        el._animFrame = null;
      }
    };
    el._animFrame = requestAnimationFrame(step);
  },

  async loadOverviewMetrics() {
    try {
      const overview = await API.getAnalyticsOverview();
      this.animateMetricValue(document.getElementById('metric-today-revenue'), overview.today_revenue || 0, { prefix: '₹', decimals: 2 });
      this.animateMetricValue(document.getElementById('metric-today-orders'), overview.today_orders || 0, { decimals: 0 });
      this.animateMetricValue(document.getElementById('metric-today-expenses'), overview.today_expenses || 0, { prefix: '₹', decimals: 2 });
      this.animateMetricValue(document.getElementById('metric-est-profit'), overview.estimated_profit || 0, { prefix: '₹', decimals: 2 });
      this.animateMetricValue(document.getElementById('metric-total-products'), overview.total_products || 0, { decimals: 0 });
      this.animateMetricValue(document.getElementById('metric-low-stock'), overview.low_stock_count || 0, { decimals: 0 });
      this.animateMetricValue(document.getElementById('metric-outstanding-udhar'), overview.total_outstanding_udhar || 0, { prefix: '₹', decimals: 2 });

      this.renderWeeklyTrendChart();
      this.loadTopSellingItems();
    } catch (e) {
      console.error('Failed to load overview metrics:', e);
    }
  },

  async renderWeeklyTrendChart() {
    try {
      const data = await API.getWeeklyTrend();
      const canvas = document.getElementById('weeklySalesChart');
      const container = canvas?.parentElement;
      if (!canvas || !container) return;

      const labels = data.map(d => d.day_name);
      const revenues = data.map(d => d.revenue);
      const expenses = data.map(d => d.expenses);
      const hasGenuineData = revenues.some(v => v > 0) || expenses.some(v => v > 0);

      if (this.weeklyChart) {
        this.weeklyChart.destroy();
        this.weeklyChart = null;
      }

      let emptyBox = document.getElementById('weekly-chart-empty');
      if (!hasGenuineData) {
        canvas.style.display = 'none';
        if (!emptyBox) {
          emptyBox = document.createElement('div');
          emptyBox.id = 'weekly-chart-empty';
          emptyBox.className = 'empty-state-box';
          emptyBox.innerHTML = `
            <div class="empty-state-icon">📊</div>
            <div class="empty-state-title">No Sales or Expenses Yet</div>
            <div class="empty-state-desc">Your 7-day revenue and expense chart will appear automatically once you record your first sale or expense via POS or Voice Assistant.</div>
          `;
          container.appendChild(emptyBox);
        }
        emptyBox.style.display = 'flex';
        return;
      }

      if (emptyBox) emptyBox.style.display = 'none';
      canvas.style.display = 'block';
      const ctx = canvas.getContext('2d');
      const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

      // Chart.js render (genuine data only)
      this.weeklyChart = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [
            {
              label: I18N.get('todayRevenue'),
              data: revenues,
              backgroundColor: '#1A3B2B',
              borderRadius: 6,
            },
            {
              label: I18N.get('todayExpenses'),
              data: expenses,
              backgroundColor: '#D9A86C',
              borderRadius: 6,
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: {
            duration: reduceMotion ? 0 : 450,
            easing: 'easeOutQuart'
          },
          plugins: {
            legend: { position: 'top', labels: { font: { family: "'Plus Jakarta Sans', sans-serif" } } }
          },
          scales: {
            y: { beginAtZero: true, grid: { color: '#ECE9DE' } },
            x: { grid: { display: false } }
          }
        }
      });
    } catch (e) {
      console.warn('Chart render error:', e);
    }
  },

  async loadTopSellingItems() {
    try {
      const items = await API.getTopSelling(5);
      const tbody = document.getElementById('top-selling-tbody');
      if (!tbody) return;

      if (!items || items.length === 0) {
        tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-muted); padding: 24px;">No items sold today yet.</td></tr>`;
        return;
      }

      tbody.innerHTML = items.map(item => `
        <tr>
          <td><strong>${item.product_name}</strong></td>
          <td>${parseFloat(item.total_quantity_sold)} ${item.unit}</td>
          <td>₹${parseFloat(item.total_sales_value).toFixed(2)}</td>
          <td><span class="badge badge-success">${item.order_appearances} orders</span></td>
        </tr>
      `).join('');
    } catch (e) {
      console.warn('Failed to load top sellers:', e);
    }
  },

  // =====================================================================
  // POS Billing Screen
  // =====================================================================
  async loadPOSCatalog() {
    try {
      this.products = await API.getProducts({ limit: 100 });
      this.renderPOSCatalog(this.products);
      this.loadCustomersForPOS();
    } catch (e) {
      console.error('POS Catalog load error:', e);
    }
  },

  renderPOSCatalog(list) {
    const grid = document.getElementById('pos-product-grid');
    if (!grid) return;

    if (!list || list.length === 0) {
      grid.innerHTML = `<div style="grid-column: 1/-1; text-align: center; color: var(--text-muted); padding: 48px;">No products found. Add products in the Inventory tab!</div>`;
      return;
    }

    grid.innerHTML = list.map(p => `
      <div class="product-tile" onclick="App.addToCartById(${p.id})">
        <div class="tile-name">${p.name}</div>
        ${p.name_secondary ? `<div class="tile-secondary">${p.name_secondary}</div>` : ''}
        <div class="tile-price">₹${parseFloat(p.selling_price).toFixed(2)} <span style="font-size: 0.75rem; font-weight: normal; color: var(--text-muted);">/ ${p.unit}</span></div>
        <div class="tile-stock">${I18N.get('stock')}: ${parseFloat(p.current_stock)} ${p.unit}</div>
      </div>
    `).join('');
  },

  filterPOSProducts(keyword) {
    const q = keyword.toLowerCase().trim();
    if (!q) {
      this.renderPOSCatalog(this.products);
      return;
    }
    const filtered = this.products.filter(p => 
      p.name.toLowerCase().includes(q) ||
      (p.name_secondary && p.name_secondary.toLowerCase().includes(q)) ||
      (p.barcode && p.barcode.toLowerCase().includes(q))
    );
    this.renderPOSCatalog(filtered);
  },

  addToCartById(productId) {
    const p = this.products.find(item => item.id === productId);
    if (p) this.addToCart(p);
  },

  addToCart(product) {
    const existing = this.cart.find(c => c.product_id === product.id);
    if (existing) {
      existing.quantity += 1;
    } else {
      this.cart.push({
        product_id: product.id,
        product_name: product.name,
        unit: product.unit || 'pcs',
        unit_price: parseFloat(product.selling_price),
        quantity: 1
      });
    }
    this.renderCart();
  },

  updateCartQty(index, delta) {
    if (this.cart[index]) {
      this.cart[index].quantity += delta;
      if (this.cart[index].quantity <= 0) {
        this.cart.splice(index, 1);
      }
      this.renderCart();
    }
  },

  removeFromCart(index) {
    this.cart.splice(index, 1);
    this.renderCart();
  },

  clearCart() {
    this.cart = [];
    this.renderCart();
  },

  renderCart() {
    const container = document.getElementById('cart-items-container');
    if (!container) return;

    if (this.cart.length === 0) {
      container.innerHTML = `<div style="text-align: center; color: var(--text-muted); padding: 32px;">Bill is empty.<br>Click items on the left to add.</div>`;
      document.getElementById('pos-subtotal').textContent = '₹0.00';
      document.getElementById('pos-grand-total').textContent = '₹0.00';
      return;
    }

    let subtotal = 0;
    container.innerHTML = this.cart.map((item, idx) => {
      const lineTotal = item.quantity * item.unit_price;
      subtotal += lineTotal;
      return `
        <div class="cart-item-row">
          <div style="flex: 1;">
            <div style="font-weight: 600;">${item.product_name}</div>
            <div style="font-size: 0.8rem; color: var(--text-muted);">₹${item.unit_price.toFixed(2)} × ${item.quantity} ${item.unit}</div>
          </div>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button class="btn btn-secondary btn-sm" onclick="App.updateCartQty(${idx}, -1)" style="padding: 2px 8px;">-</button>
            <span style="font-weight: 600; min-width: 20px; text-align: center;">${item.quantity}</span>
            <button class="btn btn-secondary btn-sm" onclick="App.updateCartQty(${idx}, 1)" style="padding: 2px 8px;">+</button>
            <span style="font-weight: 700; min-width: 60px; text-align: right;">₹${lineTotal.toFixed(2)}</span>
            <button onclick="App.removeFromCart(${idx})" style="color: var(--status-danger-text); cursor: pointer; padding: 4px;">✕</button>
          </div>
        </div>
      `;
    }).join('');

    const discountInput = document.getElementById('pos-discount-input');
    const discount = parseFloat(discountInput?.value || 0) || 0;
    const grandTotal = Math.max(0, subtotal - discount);

    document.getElementById('pos-subtotal').textContent = `₹${subtotal.toFixed(2)}`;
    document.getElementById('pos-grand-total').textContent = `₹${grandTotal.toFixed(2)}`;
  },

  async loadCustomersForPOS() {
    try {
      this.customers = await API.getCustomers();
      const select = document.getElementById('pos-customer-select');
      if (!select) return;
      select.innerHTML = `<option value="">Walk-in Cash Customer</option>` + 
        this.customers.map(c => `<option value="${c.id}">${c.name} (${c.phone || 'No phone'}) - Udhar: ₹${parseFloat(c.current_balance).toFixed(2)}</option>`).join('');
    } catch (e) {
      console.warn('Customer load error for POS:', e);
    }
  },

  async checkoutBill() {
    if (this.cart.length === 0) {
      this.showToast('Cart is empty. Add products first.');
      return;
    }

    const customerSelect = document.getElementById('pos-customer-select');
    const custId = customerSelect?.value ? parseInt(customerSelect.value) : null;
    const paymentMethod = document.getElementById('pos-payment-method')?.value || 'CASH';
    const discount = parseFloat(document.getElementById('pos-discount-input')?.value || 0) || 0;

    const salePayload = {
      customer_id: custId,
      items: this.cart.map(c => ({
        product_id: c.product_id,
        product_name: c.product_name,
        quantity: c.quantity,
        unit: c.unit,
        unit_price: c.unit_price
      })),
      discount: discount,
      tax: 0.0,
      payment_method: paymentMethod,
      payment_status: paymentMethod === 'UDHAR' ? 'PENDING' : 'PAID'
    };

    try {
      const sale = await API.createSale(salePayload);
      this.showToast(`Invoice ${sale.invoice_no} generated successfully!`);
      this.clearCart();
      this.showInvoiceModal(sale);
      this.refreshAllData();
    } catch (err) {
      this.showToast('Checkout failed: ' + err.message);
    }
  },

  showInvoiceModal(sale) {
    const modal = document.getElementById('invoice-modal');
    if (!modal) return;

    document.getElementById('inv-print-no').textContent = sale.invoice_no;
    document.getElementById('inv-print-date').textContent = new Date(sale.created_at).toLocaleString('en-IN');
    document.getElementById('inv-print-customer').textContent = sale.customer_name || 'Walk-in Customer';
    document.getElementById('inv-print-method').textContent = sale.payment_method;

    const tbody = document.getElementById('inv-print-tbody');
    tbody.innerHTML = (sale.items || []).map(item => `
      <tr>
        <td>${item.product_name}</td>
        <td>${item.quantity} ${item.unit}</td>
        <td>₹${parseFloat(item.unit_price).toFixed(2)}</td>
        <td style="text-align: right;">₹${parseFloat(item.subtotal).toFixed(2)}</td>
      </tr>
    `).join('');

    document.getElementById('inv-print-subtotal').textContent = `₹${parseFloat(sale.subtotal).toFixed(2)}`;
    document.getElementById('inv-print-discount').textContent = `₹${parseFloat(sale.discount).toFixed(2)}`;
    document.getElementById('inv-print-total').textContent = `₹${parseFloat(sale.total_amount).toFixed(2)}`;

    modal.classList.add('active');
  },

  // =====================================================================
  // Inventory Management Tab
  // =====================================================================
  async loadInventory(params = {}) {
    try {
      const prods = await API.getProducts(params);
      const tbody = document.getElementById('inventory-table-body');
      if (!tbody) return;

      if (!prods || prods.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 32px; color: var(--text-muted);">No products found in inventory.</td></tr>`;
        return;
      }

      tbody.innerHTML = prods.map(p => `
        <tr>
          <td><strong>${p.name}</strong> ${p.name_secondary ? `<br><small style="color: var(--text-muted);">${p.name_secondary}</small>` : ''}</td>
          <td><span class="badge badge-sage">${p.category}</span></td>
          <td>${p.barcode || '—'}</td>
          <td>₹${parseFloat(p.cost_price).toFixed(2)}</td>
          <td><strong>₹${parseFloat(p.selling_price).toFixed(2)}</strong></td>
          <td>
            <span class="badge ${p.is_low_stock ? 'badge-danger' : 'badge-success'}">
              ${parseFloat(p.current_stock)} ${p.unit}
            </span>
          </td>
          <td>
            <button class="btn btn-secondary btn-sm" onclick="App.openAdjustStockModal(${p.id}, '${p.name}', ${p.current_stock}, '${p.unit}')">Adjust</button>
            <button class="btn btn-secondary btn-sm" onclick="App.deleteProduct(${p.id})" style="color: var(--status-danger-text);">✕</button>
          </td>
        </tr>
      `).join('');
    } catch (e) {
      console.error('Failed to load inventory:', e);
    }
  },

  async handleAddProduct(e) {
    e.preventDefault();
    const form = e.target;
    const payload = {
      name: form.name.value,
      name_secondary: form.name_secondary.value || null,
      barcode: form.barcode.value || null,
      category: form.category.value || "General",
      unit: form.unit.value || "pcs",
      cost_price: parseFloat(form.cost_price.value) || 0,
      selling_price: parseFloat(form.selling_price.value) || 0,
      current_stock: parseFloat(form.current_stock.value) || 0,
      min_stock_level: parseFloat(form.min_stock_level.value) || 5
    };

    try {
      await API.addProduct(payload);
      this.showToast('Product added successfully!');
      this.closeModal('add-product-modal');
      form.reset();
      this.loadInventory();
      this.loadPOSCatalog();
    } catch (err) {
      this.showToast('Failed to add product: ' + err.message);
    }
  },

  openAdjustStockModal(id, name, currStock, unit) {
    document.getElementById('adjust-prod-id').value = id;
    document.getElementById('adjust-prod-name').textContent = name;
    document.getElementById('adjust-prod-curr').textContent = `${currStock} ${unit}`;
    this.openModal('adjust-stock-modal');
  },

  async handleAdjustStock(e) {
    e.preventDefault();
    const form = e.target;
    const id = parseInt(form.prod_id.value);
    const qty = parseFloat(form.qty_change.value);
    const type = form.change_type.value;
    const notes = form.notes.value;

    try {
      await API.adjustStock(id, qty, type, notes);
      this.showToast('Stock adjusted successfully!');
      this.closeModal('adjust-stock-modal');
      form.reset();
      this.loadInventory();
      this.loadPOSCatalog();
    } catch (err) {
      this.showToast('Adjustment failed: ' + err.message);
    }
  },

  async deleteProduct(id) {
    if (confirm('Are you sure you want to delete this product?')) {
      try {
        await API.deleteProduct(id);
        this.showToast('Product removed.');
        this.loadInventory();
        this.loadPOSCatalog();
      } catch (err) {
        this.showToast('Delete failed: ' + err.message);
      }
    }
  },

  // =====================================================================
  // Sales History Tab
  // =====================================================================
  async loadSalesHistory() {
    try {
      const sales = await API.getSales({ limit: 50 });
      const tbody = document.getElementById('sales-history-tbody');
      if (!tbody) return;

      if (!sales || sales.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 32px; color: var(--text-muted);">No sales recorded yet.</td></tr>`;
        return;
      }

      tbody.innerHTML = sales.map(s => `
        <tr>
          <td><strong>${s.invoice_no}</strong></td>
          <td>${new Date(s.created_at).toLocaleString('en-IN')}</td>
          <td>${s.customer_name || 'Walk-in'}</td>
          <td><strong>₹${parseFloat(s.total_amount).toFixed(2)}</strong></td>
          <td><span class="badge ${s.payment_method === 'UDHAR' ? 'badge-warning' : 'badge-sage'}">${s.payment_method}</span></td>
          <td><button class="btn btn-secondary btn-sm" onclick="App.viewSaleReceipt(${s.id})">Receipt</button></td>
        </tr>
      `).join('');
    } catch (e) {
      console.warn('Failed to load sales history:', e);
    }
  },

  async viewSaleReceipt(saleId) {
    try {
      const sale = await API.getSaleById(saleId);
      this.showInvoiceModal(sale);
    } catch (err) {
      this.showToast('Error loading receipt: ' + err.message);
    }
  },

  // =====================================================================
  // Expenses Tab
  // =====================================================================
  async loadExpenses() {
    try {
      const expenses = await API.getExpenses({ limit: 50 });
      const tbody = document.getElementById('expenses-table-body');
      if (!tbody) return;

      if (!expenses || expenses.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; padding: 32px; color: var(--text-muted);">No expenses recorded yet.</td></tr>`;
        return;
      }

      tbody.innerHTML = expenses.map(exp => `
        <tr>
          <td><strong>${exp.title}</strong></td>
          <td><span class="badge badge-sage">${exp.category}</span></td>
          <td><strong>₹${parseFloat(exp.amount).toFixed(2)}</strong></td>
          <td>${exp.expense_date}</td>
          <td><button class="btn btn-secondary btn-sm" onclick="App.deleteExpense(${exp.id})" style="color: var(--status-danger-text);">✕</button></td>
        </tr>
      `).join('');
    } catch (e) {
      console.warn('Failed to load expenses:', e);
    }
  },

  async handleAddExpense(e) {
    e.preventDefault();
    const form = e.target;
    const payload = {
      title: form.title.value,
      category: form.category.value || "General",
      amount: parseFloat(form.amount.value) || 0,
      payment_method: form.payment_method.value || "CASH",
      notes: form.notes.value || null
    };

    try {
      await API.addExpense(payload);
      this.showToast('Expense recorded!');
      this.closeModal('add-expense-modal');
      form.reset();
      this.loadExpenses();
      this.loadOverviewMetrics();
    } catch (err) {
      this.showToast('Failed to add expense: ' + err.message);
    }
  },

  async deleteExpense(id) {
    if (confirm('Delete this expense?')) {
      try {
        await API.deleteExpense(id);
        this.showToast('Expense deleted.');
        this.loadExpenses();
        this.loadOverviewMetrics();
      } catch (err) {
        this.showToast('Delete failed: ' + err.message);
      }
    }
  },

  // =====================================================================
  // Customers & Khata Tab
  // =====================================================================
  async loadCustomers() {
    try {
      this.customers = await API.getCustomers();
      const tbody = document.getElementById('customers-table-body');
      if (!tbody) return;

      if (!this.customers || this.customers.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 32px; color: var(--text-muted);">No Khata customers registered yet.</td></tr>`;
        return;
      }

      tbody.innerHTML = this.customers.map(c => `
        <tr>
          <td><strong>${c.name}</strong></td>
          <td>${c.phone || '—'}</td>
          <td>₹${parseFloat(c.credit_limit).toFixed(2)}</td>
          <td>
            <strong style="color: ${c.current_balance > 0 ? '#962828' : '#1B612C'};">
              ₹${parseFloat(c.current_balance).toFixed(2)}
            </strong>
          </td>
          <td>
            <button class="btn btn-secondary btn-sm" onclick="App.openCollectPaymentModal(${c.id}, '${c.name}', ${c.current_balance})">Pay / Credit</button>
            <button class="btn btn-secondary btn-sm" onclick="App.viewCustomerLedger(${c.id}, '${c.name}')">Ledger</button>
          </td>
        </tr>
      `).join('');
    } catch (e) {
      console.warn('Failed to load customers:', e);
    }
  },

  async handleAddCustomer(e) {
    e.preventDefault();
    const form = e.target;
    const payload = {
      name: form.name.value,
      phone: form.phone.value || null,
      address: form.address.value || null,
      credit_limit: parseFloat(form.credit_limit.value) || 5000
    };

    try {
      await API.addCustomer(payload);
      this.showToast('Customer added to Khata!');
      this.closeModal('add-customer-modal');
      form.reset();
      this.loadCustomers();
    } catch (err) {
      this.showToast('Failed to add customer: ' + err.message);
    }
  },

  openCollectPaymentModal(id, name, balance) {
    document.getElementById('khata-pay-cust-id').value = id;
    document.getElementById('khata-pay-cust-name').textContent = name;
    document.getElementById('khata-pay-cust-bal').textContent = `₹${parseFloat(balance).toFixed(2)}`;
    this.openModal('collect-payment-modal');
  },

  async handleRecordKhataTx(e) {
    e.preventDefault();
    const form = e.target;
    const id = parseInt(form.cust_id.value);
    const type = form.tx_type.value; // PAYMENT or CREDIT
    const amount = parseFloat(form.amount.value);
    const mode = form.payment_mode.value;
    const desc = form.description.value;

    try {
      await API.recordCustomerTransaction(id, {
        customer_id: id,
        type: type,
        amount: amount,
        payment_mode: mode,
        description: desc
      });
      this.showToast('Khata ledger updated!');
      this.closeModal('collect-payment-modal');
      form.reset();
      this.loadCustomers();
      this.loadOverviewMetrics();
    } catch (err) {
      this.showToast('Transaction failed: ' + err.message);
    }
  },

  async viewCustomerLedger(customerId, customerName) {
    try {
      const txs = await API.getCustomerLedger(customerId);
      const modal = document.getElementById('ledger-modal');
      document.getElementById('ledger-modal-title').textContent = `Khata Ledger – ${customerName}`;
      const tbody = document.getElementById('ledger-tbody');

      if (!txs || txs.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 24px;">No ledger entries yet.</td></tr>`;
      } else {
        tbody.innerHTML = txs.map(t => `
          <tr>
            <td>${new Date(t.created_at).toLocaleDateString('en-IN')}</td>
            <td><span class="badge ${t.type === 'PAYMENT' ? 'badge-success' : 'badge-danger'}">${t.type}</span></td>
            <td><strong>₹${parseFloat(t.amount).toFixed(2)}</strong></td>
            <td>${t.description || '—'}</td>
            <td>₹${parseFloat(t.balance_after).toFixed(2)}</td>
          </tr>
        `).join('');
      }

      modal.classList.add('active');
    } catch (err) {
      this.showToast('Failed to load ledger: ' + err.message);
    }
  },

  // =====================================================================
  // Modal Utilities
  // =====================================================================
  openModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.add('active');
  },

  closeModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove('active');
  },

  // Toast Notification
  showToast(message) {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.innerHTML = `<span>⚡</span> <span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = '0';
      setTimeout(() => toast.remove(), 300);
    }, 3500);
  },

  renderAll() {
    I18N.applyTranslations();
    if (this.currentView === 'dashboard') {
      this.switchDashboardTab(this.currentDashboardTab);
    }
  }
};

window.addEventListener('DOMContentLoaded', () => {
  App.init();
});
