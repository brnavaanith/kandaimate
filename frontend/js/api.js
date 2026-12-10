/**
 * KadaiMate - Asynchronous API Client
 * Connects frontend directly to FastAPI backend endpoints.
 */

const API = {
  baseUrl: window.location.origin,

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const headers = {
      'Content-Type': 'application/json',
      ...(options.headers || {})
    };

    try {
      const response = await fetch(url, { ...options, headers, credentials: 'include' });
      if (!response.ok) {
        if (response.status === 401 && !endpoint.includes('/api/auth/login') && !endpoint.includes('/api/auth/logout')) {
          // Session expired or revoked: clear cached display profile
          localStorage.removeItem('km_user');
          if (typeof App !== 'undefined') {
            App.currentUser = null;
            App.updateUserBadge();
            if (App.currentView === 'dashboard') {
              App.switchView('auth');
              App.showAuthAlert('Session expired. Please sign in again.', 'error');
            }
          }
        }
        const errorData = await response.json().catch(() => ({}));
        const err = new Error(errorData.detail || `Server error: ${response.status}`);
        err.status = response.status;
        throw err;
      }
      return await response.json();
    } catch (err) {
      if (!(err && err.status === 401 && endpoint.includes('/api/auth/me'))) {
        console.error(`API Error [${endpoint}]:`, err);
      }
      throw err;
    }
  },

  // Health
  getHealth() {
    return this.request('/api/health');
  },

  // Auth
  login(username, password) {
    return this.request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password })
    });
  },

  register(userData) {
    return this.request('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(userData)
    });
  },

  forgotPassword(email) {
    return this.request('/api/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email })
    });
  },

  resetPassword(token, newPassword, confirmPassword) {
    return this.request('/api/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword
      })
    });
  },

  getProfile() {
    return this.request('/api/auth/me');
  },

  logout() {
    return this.request('/api/auth/logout', { method: 'POST' });
  },

  // Inventory
  getProducts(params = {}) {
    const qs = new URLSearchParams(params).toString();
    return this.request(`/api/inventory${qs ? '?' + qs : ''}`);
  },

  addProduct(productData) {
    return this.request('/api/inventory', {
      method: 'POST',
      body: JSON.stringify(productData)
    });
  },

  updateProduct(id, productData) {
    return this.request(`/api/inventory/${id}`, {
      method: 'PUT',
      body: JSON.stringify(productData)
    });
  },

  adjustStock(id, quantityChange, changeType = 'ADJUSTMENT', notes = '') {
    return this.request(`/api/inventory/${id}/adjust`, {
      method: 'POST',
      body: JSON.stringify({ quantity_change: quantityChange, change_type: changeType, notes })
    });
  },

  deleteProduct(id) {
    return this.request(`/api/inventory/${id}`, { method: 'DELETE' });
  },

  getCategories() {
    return this.request('/api/inventory/categories');
  },

  getProductByBarcode(barcode) {
    return this.request(`/api/inventory/barcode/${encodeURIComponent(barcode)}`);
  },

  // Sales
  createSale(saleData) {
    return this.request('/api/sales', {
      method: 'POST',
      body: JSON.stringify(saleData)
    });
  },

  getSales(params = {}) {
    const qs = new URLSearchParams(params).toString();
    return this.request(`/api/sales${qs ? '?' + qs : ''}`);
  },

  getSaleById(id) {
    return this.request(`/api/sales/${id}`);
  },

  // Expenses
  getExpenses(params = {}) {
    const qs = new URLSearchParams(params).toString();
    return this.request(`/api/expenses${qs ? '?' + qs : ''}`);
  },

  addExpense(expenseData) {
    return this.request('/api/expenses', {
      method: 'POST',
      body: JSON.stringify(expenseData)
    });
  },

  deleteExpense(id) {
    return this.request(`/api/expenses/${id}`, { method: 'DELETE' });
  },

  // Customers & Khata
  getCustomers(params = {}) {
    const qs = new URLSearchParams(params).toString();
    return this.request(`/api/customers${qs ? '?' + qs : ''}`);
  },

  addCustomer(customerData) {
    return this.request('/api/customers', {
      method: 'POST',
      body: JSON.stringify(customerData)
    });
  },

  recordCustomerTransaction(customerId, transactionData) {
    return this.request(`/api/customers/${customerId}/transactions`, {
      method: 'POST',
      body: JSON.stringify(transactionData)
    });
  },

  getCustomerLedger(customerId) {
    return this.request(`/api/customers/${customerId}/ledger`);
  },

  // Analytics
  getAnalyticsOverview() {
    return this.request('/api/analytics/overview');
  },

  getWeeklyTrend() {
    return this.request('/api/analytics/weekly');
  },

  getTopSelling(limit = 5) {
    return this.request(`/api/analytics/top-selling?limit=${limit}`);
  },

  // Voice AI
  processVoiceCommand(text, language = 'en') {
    return this.request('/api/voice/process', {
      method: 'POST',
      body: JSON.stringify({ text, language })
    });
  }
};
