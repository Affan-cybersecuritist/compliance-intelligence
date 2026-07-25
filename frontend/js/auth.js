/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — auth.js
   Page 1 Authentication & Room Transition Sequence
───────────────────────────────────────────────────────────── */

function initAuthPage() {
  const tabLogin = $('tab-login-btn');
  const tabRegister = $('tab-register-btn');
  const loginForm = $('login-form');
  const registerForm = $('register-form');
  const regPwd = $('reg-pwd');

  if (tabLogin && tabRegister) {
    tabLogin.addEventListener('click', () => {
      tabLogin.classList.add('active');
      tabRegister.classList.remove('active');
      if (loginForm) loginForm.style.display = 'block';
      if (registerForm) registerForm.style.display = 'none';
    });

    tabRegister.addEventListener('click', () => {
      tabRegister.classList.add('active');
      tabLogin.classList.remove('active');
      if (registerForm) registerForm.style.display = 'block';
      if (loginForm) loginForm.style.display = 'none';
    });
  }

  if (regPwd) {
    regPwd.addEventListener('input', e => updatePasswordMeter(e.target.value));
  }

  if (loginForm) {
    loginForm.addEventListener('submit', async e => {
      e.preventDefault();
      const id = $('login-id')?.value.trim();
      const pwd = $('login-pwd')?.value;
      if (!id || !pwd) { toast('Please enter username/email and password.', 'error'); return; }

      const submitBtn = loginForm.querySelector('button[type="submit"]');
      if (submitBtn) { submitBtn.disabled = true; submitBtn.innerHTML = `<span class="step-spinner" style="display:inline-block;width:14px;height:14px;margin-right:6px"></span> Authenticating...`; }

      try {
        const res = await fetch(`${API}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username_or_email: id, password: pwd })
        });
        const data = await res.json();

        if (!res.ok) {
          throw new Error(data.detail || 'Authentication failed');
        }

        const token = data.pre_auth_token || data.token;
        window.AuthManager.savePreAuthSession(token, data.user);
        toast('Credentials verified! Entering biometric verification room...', 'info');

        if (window.showRoom) {
          window.showRoom('face-verify');
        } else {
          window.location.href = 'pages/face-verification.html';
        }

      } catch (err) {
        // A network-level failure (server unreachable, dropped connection)
        // throws before `res.ok` even exists — the old code only reset the
        // button inside the `!res.ok` branch, so that case left "Authenticating…"
        // stuck forever, permanently blocking any further login attempt in
        // this tab until a full page reload. `finally` covers every exit path.
        toast(err.message, 'error');
      } finally {
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = 'Sign In to Workspace'; }
      }
    });
  }

  if (registerForm) {
    registerForm.addEventListener('submit', async e => {
      e.preventDefault();
      const username = $('reg-username')?.value.trim();
      const email = $('reg-email')?.value.trim();
      const pwd = $('reg-pwd')?.value;
      const confirmPwd = $('reg-confirm-pwd')?.value;

      if (!username || !email || !pwd) { toast('Please fill in all required fields.', 'error'); return; }
      if (confirmPwd && pwd !== confirmPwd) { toast('Passwords do not match.', 'error'); return; }

      const submitBtn = registerForm.querySelector('button[type="submit"]');
      if (submitBtn) { submitBtn.disabled = true; submitBtn.innerHTML = `<span class="step-spinner" style="display:inline-block;width:14px;height:14px;margin-right:6px"></span> Creating Account...`; }

      try {
        const res = await fetch(`${API}/auth/register`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username, email, password: pwd })
        });
        const data = await res.json();

        if (!res.ok) {
          throw new Error(data.detail || 'Registration failed');
        }

        window.AuthManager.savePreAuthSession(data.token, data.user);
        toast('Account created! Entering biometric verification room...', 'success');

        if (window.showRoom) {
          window.showRoom('face-verify');
        } else {
          window.location.href = 'pages/face-verification.html';
        }

      } catch (err) {
        toast(err.message, 'error');
      } finally {
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = 'Create Account & Proceed'; }
      }
    });
  }
}

function updatePasswordMeter(pwd) {
  const fill = $('pwd-meter-fill');
  const reqLen = $('req-len');
  const reqUpper = $('req-upper');
  const reqLower = $('req-lower');
  const reqNum = $('req-num');
  const reqSpec = $('req-spec');

  if (!fill) return;

  const hasLen = pwd.length >= 8;
  const hasUpper = /[A-Z]/.test(pwd);
  const hasLower = /[a-z]/.test(pwd);
  const hasNum = /[0-9]/.test(pwd);
  const hasSpec = /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(pwd);

  if (reqLen) reqLen.classList.toggle('valid', hasLen);
  if (reqUpper) reqUpper.classList.toggle('valid', hasUpper);
  if (reqLower) reqLower.classList.toggle('valid', hasLower);
  if (reqNum) reqNum.classList.toggle('valid', hasNum);
  if (reqSpec) reqSpec.classList.toggle('valid', hasSpec);

  let score = 0;
  if (hasLen) score += 20;
  if (hasUpper) score += 20;
  if (hasLower) score += 20;
  if (hasNum) score += 20;
  if (hasSpec) score += 20;

  fill.style.width = `${score}%`;
  if (score < 40) fill.style.backgroundColor = 'var(--danger)';
  else if (score < 80) fill.style.backgroundColor = 'var(--warning)';
  else fill.style.backgroundColor = 'var(--success)';
}

window.initAuthPage = initAuthPage;
