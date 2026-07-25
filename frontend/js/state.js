/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — state.js
   Centralized Enterprise Authentication & Session State Manager
───────────────────────────────────────────────────────────── */

class AuthManager {
  constructor() {
    this.tokenKey = 'compliance_jwt_token';
    this.userKey = 'compliance_user';
    this.verifiedKey = 'compliance_face_verified';

    this.token = localStorage.getItem(this.tokenKey) || null;
    this.currentUser = JSON.parse(localStorage.getItem(this.userKey) || 'null');
    this.isVerified = localStorage.getItem(this.verifiedKey) === 'true';

    this.files = [];
    this.analysisResult = null;
    this.tabOrder = ['themes', 'evidence', 'gaps', 'dpdp', 'review'];
  }

  getToken() {
    return localStorage.getItem(this.tokenKey) || this.token;
  }

  getUser() {
    try {
      const stored = localStorage.getItem(this.userKey);
      return stored ? JSON.parse(stored) : this.currentUser;
    } catch (e) {
      return this.currentUser;
    }
  }

  isAuthenticated() {
    const token = this.getToken();
    const user = this.getUser();
    return !!token && !!user;
  }

  isFaceVerified() {
    return this.isAuthenticated() && localStorage.getItem(this.verifiedKey) === 'true';
  }

  savePreAuthSession(token, user) {
    if (!token || !user) return;
    this.token = token;
    this.currentUser = user;
    this.isVerified = false;
    localStorage.setItem(this.tokenKey, token);
    localStorage.setItem(this.userKey, JSON.stringify(user));
    localStorage.setItem(this.verifiedKey, 'false');
  }

  markFaceVerified() {
    this.isVerified = true;
    localStorage.setItem(this.verifiedKey, 'true');
  }

  getAuthHeaders() {
    const token = this.getToken();
    const headers = { 'Content-Type': 'application/json' };
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return headers;
  }

  logout() {
    this.token = null;
    this.currentUser = null;
    this.isVerified = false;
    this.files = [];
    this.analysisResult = null;
    localStorage.removeItem(this.tokenKey);
    localStorage.removeItem(this.userKey);
    localStorage.removeItem(this.verifiedKey);
  }
}

// Single Source of Truth available globally
window.AuthManager = new AuthManager();
window.AppState = window.AuthManager; // Backward compatibility alias
