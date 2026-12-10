/* about-feedback.js — BUILDX Firebase Authentication (Email/Password, Phone SMS OTP, Google, Apple) & Cloud Firestore Feedback Module */
import { initializeApp } from 'https://www.gstatic.com/firebasejs/11.10.0/firebase-app.js';
import {
  getAuth,
  onAuthStateChanged,
  GoogleAuthProvider,
  OAuthProvider,
  RecaptchaVerifier,
  signInWithPhoneNumber,
  signInWithPopup,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  updateProfile,
  sendPasswordResetEmail,
  signOut,
} from 'https://www.gstatic.com/firebasejs/11.10.0/firebase-auth.js';
import {
  getFirestore,
  collection,
  doc,
  getDoc,
  setDoc,
  addDoc,
  updateDoc,
  deleteDoc,
  query,
  orderBy,
  limit,
  onSnapshot,
  serverTimestamp,
} from 'https://www.gstatic.com/firebasejs/11.10.0/firebase-firestore.js';
import { createCloudDatastore } from './firebase-cloud.js?v=20261210e';

const cloudStore = createCloudDatastore();

const widgetRoots = [...document.querySelectorAll('[data-fb-prefix]')];
const aboutPanel = document.getElementById('panel-about');

if (widgetRoots.length || aboutPanel) {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));

  let app = null;
  let auth = null;
  let db = null;
  let currentUser = null;
  let currentRole = 'Civil Engineer';
  let unsubFeedback = null;
  let feedbackItems = [];
  let pendingModalClose = false;

  const formStatusEl = document.getElementById('fb-form-status');
  const feedListEl = document.getElementById('fb-feed-list');
  const authDialog = document.getElementById('auth-dialog');
  const headerAuthBtn = document.getElementById('auth-open-btn');

  const widgets = new Map();

  function resolvedDisplayName(user) {
    if (!user) return 'BUILDX Engineer';
    const raw = user.displayName?.trim()
      || (user.email ? user.email.split('@')[0] : '')
      || user.phoneNumber
      || 'BUILDX Engineer';
    return raw.slice(0, 80);
  }

  function resolvedContact(user) {
    if (!user) return '';
    return user.email || user.phoneNumber || 'Authenticated Member';
  }

  function setAlert(el, msg, type = 'info') {
    if (!el) return;
    if (!msg) {
      el.hidden = true;
      el.innerHTML = '';
      return;
    }
    el.hidden = false;
    el.innerHTML = msg;
    el.style.borderInlineStartColor = type === 'error'
      ? 'var(--red)'
      : (type === 'success' ? 'var(--green)' : 'var(--secondary)');
    el.style.background = type === 'error' ? '#fef2f2' : (type === 'success' ? '#f0fdf4' : '');
    el.style.color = type === 'error' ? '#991b1b' : '';
  }

  function broadcastStatus(msg, type = 'error') {
    widgets.forEach((w) => setAlert(w.statusEl, msg, type));
  }

  function formatFirebaseErr(err) {
    const code = err?.code || '';
    const projectId = window.__FIREBASE_CONFIG__?.projectId || 'buildx-32ba8';
    const providersUrl = `https://console.firebase.google.com/project/${esc(projectId)}/authentication/providers`;
    const domainsUrl = `https://console.firebase.google.com/project/${esc(projectId)}/authentication/settings`;
    const firestoreUrl = `https://console.firebase.google.com/project/${esc(projectId)}/firestore`;

    if (code === 'auth/unauthorized-domain') {
      const localAlt = (location.hostname === '127.0.0.1' || location.hostname === '0.0.0.0')
        ? ` Or <a href="http://localhost:${esc(location.port || '5001')}${esc(location.pathname)}${esc(location.hash)}"><strong>open via localhost:${esc(location.port || '5001')}</strong></a> (pre-authorized by Firebase).`
        : '';
      return `Domain not authorized for OAuth/Phone verification (<code>${esc(location.hostname)}</code>). Add <code>${esc(location.hostname)}</code> in <a href="${domainsUrl}" target="_blank" rel="noopener">Firebase Authorized Domains</a>.${localAlt}`;
    }
    if (code === 'auth/operation-not-allowed') {
      return `This sign-in provider is not saved/enabled yet in <a href="${providersUrl}" target="_blank" rel="noopener">Firebase Authentication Providers</a> (make sure you toggled <strong>Enable</strong> and clicked <strong>Save</strong>). For Phone OTP on Web, add a test number under <em>Phone numbers for testing</em> (no Android/iOS app setup needed).`;
    }
    if (code === 'auth/billing-not-enabled') {
      return `Real SMS OTP requires a Firebase Blaze billing plan or a configured test number in <a href="${providersUrl}" target="_blank" rel="noopener">Firebase Phone → Phone numbers for testing</a>. Google &amp; Email Sign-In remain 100% free.`;
    }
    if (code === 'auth/captcha-check-failed' || code === 'auth/invalid-app-credential') {
      return `reCAPTCHA check failed. Open via an <a href="${domainsUrl}" target="_blank" rel="noopener">Authorized Domain</a> (e.g. <code>http://localhost:5001</code>) and check the reCAPTCHA box before sending OTP.`;
    }
    if (code === 'permission-denied') {
      return `Firestore permission denied. Verify Cloud Firestore database exists and deploy <code>firestore.rules</code> in <a href="${firestoreUrl}" target="_blank" rel="noopener">Firebase Firestore Console</a>.`;
    }
    if (code === 'auth/popup-blocked') {
      return 'Login popup was blocked by the browser. Allow popups for this site or sign in using Email &amp; Password or Phone OTP.';
    }
    if (code === 'auth/popup-closed-by-user' || code === 'auth/cancelled-popup-request') {
      return 'Sign-in window closed before completing authentication.';
    }
    if (code === 'auth/account-exists-with-different-credential') {
      return 'An account already exists with the same email under another sign-in provider. Sign in using your existing provider first.';
    }
    if (code === 'auth/invalid-phone-number') {
      return 'Invalid phone number. Include country code in E.164 format, e.g. <code>+91 9876543210</code> or <code>+1 5550101234</code>.';
    }
    if (code === 'auth/invalid-verification-code') {
      return 'Incorrect 6-digit SMS verification code. Check your message and try again.';
    }
    if (code === 'auth/code-expired') {
      return 'That verification code expired. Click <strong>Change Phone</strong> and request a new OTP.';
    }
    if (code === 'auth/too-many-requests' || code === 'auth/quota-exceeded') {
      return 'Too many verification attempts or daily Spark SMS quota (10/day) reached. Try again later or use Google / Email sign-in.';
    }
    if (code === 'auth/email-already-in-use') {
      return 'An account with this email already exists. Switch to <strong>Sign In</strong> above or reset your password.';
    }
    if (code === 'auth/invalid-credential' || code === 'auth/wrong-password' || code === 'auth/user-not-found') {
      return 'Incorrect email or password. Try again or use <strong>Forgot Password</strong>.';
    }
    return esc(err?.message || String(err));
  }

  function updateFeedbackComposerState(user) {
    const submitBtn = document.getElementById('fb-submit-btn');
    const submitHint = document.getElementById('fb-submit-hint');
    if (submitBtn) submitBtn.disabled = false;
    if (submitHint) {
      submitHint.textContent = user
        ? `Signed in as ${resolvedDisplayName(user)} — publishes directly to Cloud Firestore.`
        : 'Sign in with Google, Apple, Email, or Phone SMS to publish.';
    }
  }

  function updateGlobalUserState(user) {
    if (user) {
      window.__fbCurrentUser = {
        uid: user.uid,
        displayName: resolvedDisplayName(user),
        contact: resolvedContact(user),
        role: currentRole,
      };
      if (headerAuthBtn) {
        headerAuthBtn.textContent = `👤 ${resolvedDisplayName(user)}`;
      }
    } else {
      window.__fbCurrentUser = null;
    }
    window.dispatchEvent(new CustomEvent('buildx:firebase-auth', {
      detail: { user: window.__fbCurrentUser },
    }));
  }

  async function syncUserProfileDoc(user, preferredRole) {
    if (!db || !user) return;
    try {
      const userRef = doc(db, 'users', user.uid);
      const snap = await getDoc(userRef);
      const existing = snap.exists() ? snap.data() : {};
      const nextRole = (preferredRole || existing.profession || currentRole || 'Civil Engineer').slice(0, 60);
      currentRole = nextRole;

      await setDoc(userRef, {
        uid: user.uid,
        displayName: resolvedDisplayName(user),
        email: user.email || '',
        profession: nextRole,
        updatedAt: serverTimestamp(),
      }, { merge: true });

      widgets.forEach((w) => {
        if (w.roleSelect) w.roleSelect.value = nextRole;
      });
    } catch (_) {
      // Do not block authentication state if Firestore database has not been provisioned yet.
    }
  }

  function renderAvatar(el, user) {
    if (!el) return;
    const name = resolvedDisplayName(user);
    const initial = (name[0] || 'E').toUpperCase();
    el.textContent = initial;
    if (user?.photoURL && /^https:\/\//i.test(user.photoURL)) {
      const img = document.createElement('img');
      img.src = user.photoURL;
      img.alt = `${name} avatar`;
      img.referrerPolicy = 'no-referrer';
      img.style.cssText = 'width:100%;height:100%;border-radius:50%;object-fit:cover;display:block';
      img.addEventListener('error', () => {
        el.textContent = initial;
      }, { once: true });
      el.innerHTML = '';
      el.appendChild(img);
    }
  }

  function initAuthWidget(rootEl) {
    const prefix = rootEl.dataset.fbPrefix;
    if (!prefix) return;

    const byId = (suffix) => document.getElementById(`fb-${prefix}-${suffix}`);
    const statusEl = byId('status');
    const loggedOutEl = byId('logged-out');
    const loggedInEl = byId('logged-in');
    const modeBtns = [...rootEl.querySelectorAll('[data-fb-mode]')];
    const channelBtns = [...rootEl.querySelectorAll('[data-fb-channel]')];
    const googleBtn = rootEl.querySelector('[data-fb-google]');
    const appleBtn = rootEl.querySelector('[data-fb-apple]');

    const emailForm = rootEl.querySelector('[data-fb-email-form]');
    const modeValEl = byId('mode-val');
    const nameWrap = byId('name-wrap');
    const nameInput = byId('name');
    const emailInput = byId('email');
    const pwInput = byId('password');
    const pwToggleBtn = rootEl.querySelector('[data-fb-pw-toggle]');
    const emailSubmitBtn = byId('email-submit');
    const resetPwBtn = byId('reset-btn');

    const phoneWrap = byId('phone-wrap');
    const phoneForm = rootEl.querySelector('[data-fb-phone-form]');
    const phoneInput = byId('phone');
    const recaptchaHost = document.getElementById(`fb-recaptcha-${prefix}`);
    const sendOtpBtn = byId('send-otp-btn');
    const otpForm = rootEl.querySelector('[data-fb-otp-form]');
    const otpInput = byId('otp');
    const changePhoneBtn = rootEl.querySelector('[data-fb-change-phone]');

    const avatarEl = byId('avatar');
    const userNameEl = byId('user-name');
    const userContactEl = byId('user-contact');
    const userUidEl = byId('user-uid');
    const roleSelect = rootEl.querySelector('[data-fb-role-select]');
    const saveProfileBtn = rootEl.querySelector('[data-fb-save-profile]');
    const logoutBtn = rootEl.querySelector('[data-fb-logout]');

    let recaptchaVerifier = null;
    let confirmationResult = null;
    let otpAbortCtrl = null;

    function clearRecaptcha() {
      const prev = recaptchaVerifier;
      if (recaptchaVerifier) {
        try { recaptchaVerifier.clear(); } catch (_) {}
        recaptchaVerifier = null;
      }
      if (window.recaptchaVerifier && window.recaptchaVerifier === prev) {
        window.recaptchaVerifier = null;
      }
      if (recaptchaHost) recaptchaHost.innerHTML = '';
    }

    async function ensureRecaptcha() {
      if (!auth || !recaptchaHost) return null;
      if (recaptchaVerifier) return recaptchaVerifier;
      recaptchaHost.innerHTML = '';
      recaptchaVerifier = new RecaptchaVerifier(auth, recaptchaHost, {
        size: 'invisible',
        callback: () => {},
        'expired-callback': () => {
          clearRecaptcha();
          setAlert(statusEl, 'reCAPTCHA session expired. Click Send 6-Digit SMS Code again.', 'info');
        },
      });
      window.recaptchaVerifier = recaptchaVerifier;
      await recaptchaVerifier.render();
      return recaptchaVerifier;
    }

    function abortWebOtp() {
      if (otpAbortCtrl) {
        otpAbortCtrl.abort();
        otpAbortCtrl = null;
      }
    }

    function resetPhoneFlow({ clearAlert = false } = {}) {
      abortWebOtp();
      confirmationResult = null;
      if (phoneForm) phoneForm.hidden = false;
      if (otpForm) otpForm.hidden = true;
      if (otpInput) otpInput.value = '';
      if (clearAlert) setAlert(statusEl, '');
    }

    function setMode(mode) {
      const m = mode === 'signup' ? 'signup' : 'login';
      if (modeValEl) modeValEl.value = m;
      if (nameWrap) nameWrap.hidden = m !== 'signup';
      if (nameInput) nameInput.required = m === 'signup';
      if (pwInput) pwInput.autocomplete = m === 'signup' ? 'new-password' : 'current-password';
      if (emailSubmitBtn) {
        emailSubmitBtn.textContent = m === 'signup' ? '✨ Create Free Account' : '🔓 Sign In with Email';
      }
      if (resetPwBtn) resetPwBtn.hidden = m === 'signup';
      modeBtns.forEach((btn) => {
        const active = btn.dataset.fbMode === m;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', String(active));
      });
    }

    function setChannel(channel) {
      const ch = channel === 'phone' ? 'phone' : 'email';
      // Top-layer <dialog.showModal()> blocks interactive Google reCAPTCHA challenges appended to <body>.
      // Route modal Phone OTP cleanly to the inline About panel Phone Auth form so reCAPTCHA never hides behind the modal.
      if (ch === 'phone' && prefix === 'modal' && authDialog?.open) {
        authDialog.close();
        window.selectSuiteTab?.('tab-about');
        const aboutPhoneBtn = document.querySelector('#fb-auth-widget-about [data-fb-channel="phone"]');
        aboutPhoneBtn?.click();
        return;
      }
      if (emailForm) emailForm.hidden = ch !== 'email';
      if (phoneWrap) phoneWrap.hidden = ch !== 'phone';
      channelBtns.forEach((btn) => {
        const active = btn.dataset.fbChannel === ch;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', String(active));
      });
      if (ch === 'phone') {
        ensureRecaptcha().catch(() => {});
        phoneInput?.focus();
      } else {
        abortWebOtp();
        emailInput?.focus();
      }
    }

    function startWebOtpListener() {
      abortWebOtp();
      if (!('OTPCredential' in window) || !navigator.credentials?.get) return;
      otpAbortCtrl = new AbortController();
      navigator.credentials.get({
        otp: { transport: ['sms'] },
        signal: otpAbortCtrl.signal,
      }).then((cred) => {
        if (cred?.code && otpInput) {
          otpInput.value = String(cred.code).replace(/\D/g, '').slice(0, 6);
          otpForm?.requestSubmit();
        }
      }).catch(() => {});
    }

    function markInteractiveModalAuth() {
      if (prefix === 'modal') pendingModalClose = true;
    }

    modeBtns.forEach((btn) => {
      btn.addEventListener('click', () => setMode(btn.dataset.fbMode));
    });

    channelBtns.forEach((btn) => {
      btn.addEventListener('click', () => setChannel(btn.dataset.fbChannel));
    });

    pwToggleBtn?.addEventListener('click', () => {
      if (!pwInput) return;
      const reveal = pwInput.type === 'password';
      pwInput.type = reveal ? 'text' : 'password';
      pwToggleBtn.setAttribute('aria-pressed', String(reveal));
      pwToggleBtn.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
      pwToggleBtn.textContent = reveal ? '🙈 Hide' : '👁 Show';
    });

    googleBtn?.addEventListener('click', async () => {
      if (!auth) {
        setAlert(statusEl, 'Firebase authentication is still initializing. Please try again in a moment.', 'error');
        return;
      }
      setAlert(statusEl, '');
      markInteractiveModalAuth();
      try {
        await signInWithPopup(auth, new GoogleAuthProvider());
      } catch (err) {
        pendingModalClose = false;
        setAlert(statusEl, formatFirebaseErr(err), 'error');
      }
    });

    appleBtn?.addEventListener('click', async () => {
      if (!auth) {
        setAlert(statusEl, 'Firebase authentication is still initializing. Please try again in a moment.', 'error');
        return;
      }
      setAlert(statusEl, '');
      markInteractiveModalAuth();
      try {
        const provider = new OAuthProvider('apple.com');
        provider.addScope('email');
        provider.addScope('name');
        await signInWithPopup(auth, provider);
      } catch (err) {
        pendingModalClose = false;
        const msg = formatFirebaseErr(err);
        const hint = err?.code === 'auth/operation-not-allowed'
          ? `${msg} (Note: Apple Sign-In also requires HTTPS and an Apple Services ID configured in Firebase Console.)`
          : msg;
        setAlert(statusEl, hint, 'error');
      }
    });

    emailForm?.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!auth) return;
      const mode = modeValEl?.value === 'signup' ? 'signup' : 'login';
      const email = (emailInput?.value || '').trim();
      const pw = pwInput?.value || '';
      const fullName = (nameInput?.value || '').trim();

      if (!email || !pw) {
        setAlert(statusEl, 'Enter both your email address and password.', 'error');
        return;
      }
      if (mode === 'signup' && pw.length < 6) {
        setAlert(statusEl, 'Password must be at least 6 characters long.', 'error');
        pwInput?.focus();
        return;
      }

      setAlert(statusEl, '');
      markInteractiveModalAuth();
      if (emailSubmitBtn) emailSubmitBtn.disabled = true;
      try {
        if (mode === 'signup') {
          const cred = await createUserWithEmailAndPassword(auth, email, pw);
          if (fullName) {
            await updateProfile(cred.user, { displayName: fullName.slice(0, 80) });
          }
          await syncUserProfileDoc(cred.user, roleSelect?.value);
          updateGlobalUserState(cred.user);
        } else {
          await signInWithEmailAndPassword(auth, email, pw);
        }
      } catch (err) {
        pendingModalClose = false;
        setAlert(statusEl, formatFirebaseErr(err), 'error');
      } finally {
        if (emailSubmitBtn) emailSubmitBtn.disabled = false;
      }
    });

    resetPwBtn?.addEventListener('click', async () => {
      if (!auth) return;
      const email = (emailInput?.value || '').trim();
      if (!email) {
        setAlert(statusEl, 'Enter your email address first, then click Forgot Password.', 'error');
        emailInput?.focus();
        return;
      }
      try {
        await sendPasswordResetEmail(auth, email);
        setAlert(statusEl, `Password reset link sent to <strong>${esc(email)}</strong>.`, 'success');
      } catch (err) {
        setAlert(statusEl, formatFirebaseErr(err), 'error');
      }
    });

    phoneForm?.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!auth) {
        setAlert(statusEl, 'Firebase authentication is still connecting — wait 1 second and try again.', 'info');
        return;
      }
      if (!recaptchaHost) return;
      const rawPhone = (phoneInput?.value || '').trim();
      const normalized = rawPhone.replace(/[\s()-]/g, '');
      if (!/^\+\d{8,15}$/.test(normalized)) {
        setAlert(statusEl, 'Enter phone number with country code (E.164 format), e.g. <code>+919876543210</code>.', 'error');
        phoneInput?.focus();
        return;
      }

      setAlert(statusEl, 'Verifying reCAPTCHA and requesting 6-digit SMS OTP from Firebase...', 'info');
      if (sendOtpBtn) sendOtpBtn.disabled = true;
      try {
        const appVerifier = await ensureRecaptcha();
        confirmationResult = await signInWithPhoneNumber(auth, normalized, appVerifier);
        window.confirmationResult = confirmationResult;
        if (phoneForm) phoneForm.hidden = true;
        if (otpForm) otpForm.hidden = false;
        setAlert(
          statusEl,
          `6-digit SMS code requested for <strong>${esc(normalized)}</strong>. If SMS does not arrive within 60s, check <em>SMS region policy</em> (allow +91) &amp; Spark 10/day quota, or add a test number in Firebase Console.`,
          'success',
        );
        otpInput?.focus();
        startWebOtpListener();
      } catch (err) {
        clearRecaptcha();
        const rawCode = err?.code ? ` <small>(<code>${esc(err.code)}</code>)</small>` : '';
        setAlert(statusEl, `${formatFirebaseErr(err)}${rawCode}`, 'error');
      } finally {
        if (sendOtpBtn) sendOtpBtn.disabled = false;
      }
    });

    otpInput?.addEventListener('input', () => {
      otpInput.value = otpInput.value.replace(/\D/g, '').slice(0, 6);
    });

    otpForm?.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!confirmationResult) {
        setAlert(statusEl, 'Verification session expired. Request a new SMS code.', 'error');
        resetPhoneFlow();
        return;
      }
      const code = (otpInput?.value || '').trim().replace(/\D/g, '');
      if (code.length < 6) {
        setAlert(statusEl, 'Enter the 6-digit code sent via SMS.', 'error');
        otpInput?.focus();
        return;
      }
      abortWebOtp();
      setAlert(statusEl, 'Verifying SMS OTP code...', 'info');
      markInteractiveModalAuth();
      try {
        const cred = await confirmationResult.confirm(code);
        await syncUserProfileDoc(cred.user, roleSelect?.value);
        resetPhoneFlow({ clearAlert: true });
        clearRecaptcha();
      } catch (err) {
        pendingModalClose = false;
        setAlert(statusEl, formatFirebaseErr(err), 'error');
      }
    });

    changePhoneBtn?.addEventListener('click', () => {
      resetPhoneFlow({ clearAlert: true });
      clearRecaptcha();
      phoneInput?.focus();
    });

    saveProfileBtn?.addEventListener('click', async () => {
      if (!db || !currentUser) return;
      const chosenRole = (roleSelect?.value || 'Civil Engineer').slice(0, 60);
      try {
        await setDoc(doc(db, 'users', currentUser.uid), {
          uid: currentUser.uid,
          displayName: resolvedDisplayName(currentUser),
          email: currentUser.email || '',
          profession: chosenRole,
          updatedAt: serverTimestamp(),
        }, { merge: true });
        currentRole = chosenRole;
        widgets.forEach((w) => {
          if (w.roleSelect) w.roleSelect.value = chosenRole;
        });
        updateGlobalUserState(currentUser);
        setAlert(statusEl, `Saved engineering discipline: <strong>${esc(chosenRole)}</strong>.`, 'success');
      } catch (err) {
        setAlert(statusEl, formatFirebaseErr(err), 'error');
      }
    });

    logoutBtn?.addEventListener('click', async () => {
      if (!auth) return;
      pendingModalClose = false;
      try {
        await signOut(auth);
        resetPhoneFlow({ clearAlert: true });
        clearRecaptcha();
        setAlert(statusEl, 'Signed out cleanly.', 'info');
      } catch (err) {
        setAlert(statusEl, formatFirebaseErr(err), 'error');
      }
    });

    const controller = {
      prefix,
      statusEl,
      roleSelect,
      renderUser(user) {
        if (user) {
          if (loggedOutEl) loggedOutEl.hidden = true;
          if (loggedInEl) loggedInEl.hidden = false;
          renderAvatar(avatarEl, user);
          if (userNameEl) userNameEl.textContent = resolvedDisplayName(user);
          if (userContactEl) userContactEl.textContent = resolvedContact(user);
          if (userUidEl) userUidEl.textContent = user.uid.slice(0, 12);
          if (roleSelect && currentRole) roleSelect.value = currentRole;
          setAlert(statusEl, '');
        } else {
          if (loggedOutEl) loggedOutEl.hidden = false;
          if (loggedInEl) loggedInEl.hidden = true;
        }
      },
    };

    setMode('login');
    setChannel('email');
    widgets.set(prefix, controller);
  }

  function subscribeFeedback() {
    if (!db) return;
    if (unsubFeedback) {
      unsubFeedback();
      unsubFeedback = null;
    }
    if (!currentUser) {
      feedbackItems = [];
      renderFeedbackFeed();
      return;
    }
    const q = query(collection(db, 'feedback'), orderBy('createdAt', 'desc'), limit(60));
    unsubFeedback = onSnapshot(
      q,
      (snap) => {
        feedbackItems = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
        renderFeedbackFeed();
      },
      (err) => {
        if (feedListEl) {
          feedListEl.innerHTML = `<div class="alert alert-info" style="border-inline-start-color:var(--red)">${formatFirebaseErr(err)}</div>`;
        }
      },
    );
  }

  function renderFeedbackFeed() {
    const scope = document.getElementById('fb-filter-scope')?.value || 'all';
    const cat = document.getElementById('fb-filter-cat')?.value || 'all';

    const total = feedbackItems.length;
    const avgRating = total
      ? (feedbackItems.reduce((s, it) => s + Number(it.rating || 5), 0) / total).toFixed(1)
      : '—';
    const featCount = feedbackItems.filter((it) => it.category === 'Feature Request').length;
    const bugCount = feedbackItems.filter((it) => it.category === 'Bug Report').length;

    const setKpi = (id, v) => {
      const el = document.getElementById(id);
      if (el) el.textContent = String(v);
    };
    setKpi('fb-kpi-total', total);
    setKpi('fb-kpi-rating', avgRating === '—' ? '—' : `${avgRating} ★`);
    setKpi('fb-kpi-features', featCount);
    setKpi('fb-kpi-bugs', bugCount);

    if (!feedListEl) return;
    if (!currentUser) {
      feedListEl.innerHTML = '<div class="alert alert-info">Sign in with Google, Apple, Email, or Phone SMS above to load and publish community feedback in Cloud Firestore.</div>';
      return;
    }

    const filtered = feedbackItems.filter((it) => {
      if (scope === 'mine' && it.uid !== currentUser.uid) return false;
      if (cat !== 'all' && it.category !== cat) return false;
      return true;
    });

    if (!filtered.length) {
      feedListEl.innerHTML = '<div class="alert alert-info">No feedback entries match this filter yet. Be the first to submit one!</div>';
      return;
    }

    feedListEl.innerHTML = filtered.map((it) => {
      const isOwner = currentUser && it.uid === currentUser.uid;
      const ratingNum = Math.max(1, Math.min(5, Number(it.rating || 5)));
      const stars = '★'.repeat(ratingNum) + '☆'.repeat(5 - ratingNum);
      const dt = it.createdAt?.toDate ? it.createdAt.toDate().toLocaleDateString() : 'Just now';
      return `
        <article style="border:1px solid var(--border);border-radius:10px;padding:14px;background:var(--card);display:flex;flex-direction:column;gap:8px">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
            <div>
              <span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:0.72rem;font-weight:700;background:#dbeafe;color:#1e40af">${esc(it.category || 'Feedback')}</span>
              <span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:0.72rem;font-weight:700;background:#f1f5f9;color:#334155">${esc(it.module || 'General')}</span>
            </div>
            <span style="color:#f59e0b;font-weight:800;font-size:0.9rem" aria-label="${ratingNum} out of 5 stars">${stars}</span>
          </div>
          <h4 style="font-size:0.96rem;margin:0">${esc(it.title)}</h4>
          <p style="font-size:0.84rem;color:var(--text);white-space:pre-wrap;margin:0">${esc(it.message)}</p>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border-top:1px solid var(--border);padding-top:8px;margin-top:auto;font-size:0.75rem;color:var(--muted)">
            <span><strong>${esc(it.authorName || 'BUILDX Engineer')}</strong> · ${esc(it.authorRole || 'Civil Engineer')} · ${esc(dt)}</span>
            ${isOwner ? `<div style="display:flex;gap:6px">
              <button type="button" class="cad-btn" data-fb-edit="${esc(it.id)}" title="Edit your feedback">✏️ Edit</button>
              <button type="button" class="cad-btn" data-fb-del="${esc(it.id)}" title="Delete your feedback">🗑️</button>
            </div>` : `<span>${esc(it.status || 'Open')}</span>`}
          </div>
        </article>`;
    }).join('');
  }

  document.getElementById('fb-submit-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!db || !currentUser) {
      setAlert(formStatusEl, 'Please sign in first using Google, Apple, Email, or Phone SMS to publish feedback.', 'error');
      return;
    }
    const catEl = document.getElementById('fb-category');
    const modEl = document.getElementById('fb-module');
    const ratingEl = document.querySelector('input[name="fb-rating"]:checked');
    const titleEl = document.getElementById('fb-title');
    const msgEl = document.getElementById('fb-message');
    const submitBtn = document.getElementById('fb-submit-btn');

    const title = (titleEl?.value || '').trim();
    const message = (msgEl?.value || '').trim();
    if (title.length < 3 || message.length < 5) {
      setAlert(formStatusEl, 'Please enter a descriptive summary (at least 3 chars) and details (at least 5 chars).', 'error');
      return;
    }

    const aboutRoleEl = widgets.get('about')?.roleSelect || widgets.get('modal')?.roleSelect;
    const authorRole = (aboutRoleEl?.value || currentRole || 'Civil Engineer').slice(0, 60);
    const rating = Math.max(1, Math.min(5, Math.round(Number(ratingEl?.value || 5))));

    if (submitBtn) submitBtn.disabled = true;
    setAlert(formStatusEl, 'Saving feedback to Cloud Firestore...', 'info');
    try {
      await addDoc(collection(db, 'feedback'), {
        uid: currentUser.uid,
        authorName: resolvedDisplayName(currentUser),
        authorRole,
        category: (catEl?.value || 'Feature Request').slice(0, 40),
        module: (modEl?.value || 'General').slice(0, 60),
        rating,
        title: title.slice(0, 120),
        message: message.slice(0, 2000),
        status: 'Open',
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
      if (titleEl) titleEl.value = '';
      if (msgEl) msgEl.value = '';
      setAlert(formStatusEl, 'Thank you! Your feedback has been saved to BUILDX Cloud Firestore.', 'success');
    } catch (err) {
      setAlert(formStatusEl, formatFirebaseErr(err), 'error');
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });

  document.getElementById('fb-filter-scope')?.addEventListener('change', renderFeedbackFeed);
  document.getElementById('fb-filter-cat')?.addEventListener('change', renderFeedbackFeed);
  document.getElementById('fb-refresh-btn')?.addEventListener('click', subscribeFeedback);

  feedListEl?.addEventListener('click', async (e) => {
    const delBtn = e.target.closest('[data-fb-del]');
    if (delBtn && db && currentUser) {
      const id = delBtn.dataset.fbDel;
      if (!window.confirm('Delete your feedback entry from Firestore?')) return;
      try {
        await deleteDoc(doc(db, 'feedback', id));
        setAlert(formStatusEl, 'Deleted feedback entry.', 'info');
      } catch (err) {
        setAlert(formStatusEl, formatFirebaseErr(err), 'error');
      }
      return;
    }

    const editBtn = e.target.closest('[data-fb-edit]');
    if (editBtn && db && currentUser) {
      const id = editBtn.dataset.fbEdit;
      const item = feedbackItems.find((x) => x.id === id);
      if (!item) return;
      const nextMsg = window.prompt('Update your feedback details:', item.message || '');
      if (nextMsg === null) return;
      const cleanMsg = nextMsg.trim();
      if (cleanMsg.length < 5) {
        setAlert(formStatusEl, 'Updated feedback must be at least 5 characters.', 'error');
        return;
      }
      try {
        await updateDoc(doc(db, 'feedback', id), {
          message: cleanMsg.slice(0, 2000),
          updatedAt: serverTimestamp(),
        });
        setAlert(formStatusEl, 'Updated your feedback in Firestore.', 'success');
      } catch (err) {
        setAlert(formStatusEl, formatFirebaseErr(err), 'error');
      }
    }
  });

  async function initFirebase() {
    let cfg = window.__FIREBASE_CONFIG__ || {};
    if (!cfg.apiKey || !cfg.projectId) {
      try {
        const res = await fetch('/api/firebase/config');
        const data = await res.json();
        if (data?.firebaseConfig?.projectId) cfg = data.firebaseConfig;
      } catch (_) {}
    }

    if (!cfg?.apiKey || !cfg?.projectId) {
      broadcastStatus('Firebase configuration is missing. Configure <code>FIREBASE_WEB_CONFIG</code> to enable sign-in &amp; Firestore feedback.', 'error');
      return;
    }

    try {
      app = initializeApp(cfg);
      auth = getAuth(app);
      try { auth.useDeviceLanguage?.(); } catch (_) {}
      db = getFirestore(app);
      const pill = document.getElementById('fb-conn-pill');
      if (pill) pill.textContent = cfg.projectId;

      onAuthStateChanged(auth, async (user) => {
        currentUser = user;
        widgets.forEach((w) => w.renderUser(user));
        updateFeedbackComposerState(user);
        updateGlobalUserState(user);
        cloudStore.setContext(db, user);

        if (user) {
          await syncUserProfileDoc(user);
          if (pendingModalClose && authDialog?.open) {
            pendingModalClose = false;
            authDialog.close();
          }
        }
        subscribeFeedback();
      });
    } catch (err) {
      broadcastStatus(`Firebase initialization error: ${formatFirebaseErr(err)}`, 'error');
    }
  }

  widgetRoots.forEach(initAuthWidget);
  initFirebase();
}
