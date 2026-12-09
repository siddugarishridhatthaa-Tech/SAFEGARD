/**
 * GuardNexa-safety - Full-Function User Onboarding Wizard & Strict Authentication Gate
 * Asks for every basic, medical, emergency, and WhatsApp contact detail with SMS OTP verification.
 * Enforces mandatory sign-in gate: Cannot enter or view the dashboard until authenticated.
 */
class SafeGridOnboardingWizard {
    constructor() {
        this.currentStep = 1; // 1: Role, 2: Personal & Medical, 3: Emergency Contacts, 4: Safety & Home Zone, 5: OTP
        this.selectedRole = "PARENT"; // PARENT or USER (Son)
        this.formData = {};
        this.currentUser = JSON.parse(localStorage.getItem("safegrid_custom_user") || "null");

        this.init();
    }

    init() {
        if (!this.currentUser) {
            // Mandatory Gate: Lock dashboard immediately
            setTimeout(() => {
                this.openWizard("PARENT", true);
            }, 300);
        } else {
            this.applyUserSession(this.currentUser);
        }
        this.initRealBatterySync();
    }

    openWizard(initialRole = "PARENT", isGateLock = false) {
        this.selectedRole = initialRole;
        this.currentStep = 1;
        const modal = document.getElementById("onboarding-wizard-modal");
        if (modal) modal.classList.remove("hidden");

        const closeBtn = document.getElementById("btn-close-wiz-modal");
        const gateWarning = document.getElementById("wiz-gate-warning");

        if (!this.currentUser || isGateLock) {
            if (closeBtn) closeBtn.classList.add("hidden");
            if (gateWarning) gateWarning.classList.remove("hidden");
        } else {
            if (closeBtn) closeBtn.classList.remove("hidden");
            if (gateWarning) gateWarning.classList.add("hidden");
        }

        this.renderStep();
    }

    closeWizard() {
        if (!this.currentUser) {
            window.showToast("🔒 Access Denied: Please complete the sign-in & OTP verification process to enter GuardNexa-safety.", "warning", 4000);
            return;
        }
        const modal = document.getElementById("onboarding-wizard-modal");
        if (modal) modal.classList.add("hidden");
    }

    setRole(role) {
        this.selectedRole = role;
        this.goToStep(2);
    }

    goToStep(step) {
        if (step > this.currentStep) {
            if (!this.validateCurrentStep()) return;
        }
        this.currentStep = step;
        this.renderStep();
    }

    validateCurrentStep() {
        if (this.currentStep === 2) {
            const name = document.getElementById("wiz-full-name")?.value.trim();
            const phone = document.getElementById("wiz-phone")?.value.trim();
            if (!name || !phone) {
                window.showToast("Please fill in your Full Name and Mobile Number to proceed.", "warning");
                return false;
            }
        } else if (this.currentStep === 3) {
            const contactName = document.getElementById("wiz-contact-name")?.value.trim();
            const contactPhone = document.getElementById("wiz-contact-phone")?.value.trim();
            const parentWhatsApp = document.getElementById("wiz-parent-whatsapp")?.value.trim();
            if (!contactName || !contactPhone) {
                window.showToast("Please provide at least one Primary Emergency Contact.", "warning");
                return false;
            }
            if (!parentWhatsApp) {
                window.showToast("Please provide the Parent's WhatsApp Number for emergency rescue dispatch.", "warning");
                return false;
            }
        }
        return true;
    }

    renderStep() {
        for (let i = 1; i <= 5; i++) {
            const stepEl = document.getElementById(`wiz-step-${i}`);
            const tabEl = document.getElementById(`wiz-nav-step-${i}`);
            if (stepEl) stepEl.classList.toggle("hidden", i !== this.currentStep);
            if (tabEl) {
                tabEl.classList.toggle("bg-indigo-600", i === this.currentStep);
                tabEl.classList.toggle("text-white", i === this.currentStep);
                tabEl.classList.toggle("bg-gray-800", i !== this.currentStep);
                tabEl.classList.toggle("text-gray-400", i !== this.currentStep);
            }
        }

        const roleBadge = document.getElementById("wiz-current-role-badge");
        if (roleBadge) {
            roleBadge.innerText = this.selectedRole === "PARENT" ? "👨‍👩‍👧 PARENT / GUARDIAN SETUP" : "📱 SON / WARD SETUP";
        }

        if (this.currentStep === 5) {
            const pInput = document.getElementById("wiz-step5-phone");
            const fromStep2 = document.getElementById("wiz-phone")?.value.trim();
            if (pInput && fromStep2) pInput.value = fromStep2;
        }
    }

    async sendOtpToPhone() {
        const phoneInput = document.getElementById("wiz-step5-phone") || document.getElementById("wiz-phone");
        const phone = phoneInput ? phoneInput.value.trim() : "";
        if (!phone) {
            window.showToast("Please enter your mobile phone number to receive the OTP.", "warning");
            return;
        }

        const banner = document.getElementById("wiz-step5-sent-notice");
        if (banner) {
            banner.classList.remove("hidden");
            banner.innerHTML = `<div class="flex items-center space-x-2 text-indigo-300"><span>⏳</span> <span>Sending 6-digit OTP to <b>${phone}</b> via WhatsApp &amp; SMS...</span></div>`;
        }

        try {
            const res = await fetch("/api/auth/send-otp-quick", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    phone_number: phone,
                    full_name: document.getElementById("wiz-full-name")?.value.trim() || "GuardNexa-safety User",
                    role: this.selectedRole || "USER"
                })
            });
            const data = await res.json();

            if (data.status === "success") {
                this.formData = this.formData || {};
                this.formData.phone_number = phone;

                if (banner) {
                    banner.classList.remove("hidden");
                    if (data.whatsapp_sent || data.sms_sent) {
                        banner.className = "max-w-xs mx-auto p-3 bg-emerald-950/95 border border-emerald-500 rounded-2xl text-xs text-emerald-300 text-left space-y-1 shadow-xl";
                        banner.innerHTML = `
                            <div class="font-black text-sm">✅ OTP Sent to ${data.phone_number}</div>
                            <div class="text-[11px] text-gray-300">Check your registered WhatsApp / SMS messages and enter the 6-digit code below.</div>
                        `;
                    } else {
                        banner.className = "max-w-xs mx-auto p-3 bg-amber-950/95 border border-amber-500 rounded-2xl text-xs text-amber-200 text-left space-y-1 shadow-xl";
                        banner.innerHTML = `
                            <div class="font-black text-sm">⚠️ Gateway Keys Needed for Live Delivery</div>
                            <div class="text-[11px] text-amber-100/90">OTP generated for <b>${data.phone_number}</b>. Configure Twilio / Meta WhatsApp API keys in <code>.env</code> or Vercel to deliver OTPs directly to mobile.</div>
                        `;
                    }
                }

                const otpInput = document.getElementById("wiz-otp-code");
                if (otpInput) {
                    otpInput.value = "";
                    otpInput.focus();
                }
                window.showToast(data.message || `📩 Verification OTP sent to ${data.phone_number}`, "success");
            } else {
                window.showToast(`Error: ${data.detail || 'Could not send OTP'}`, "error");
            }
        } catch (e) {
            console.error("Failed to send OTP:", e);
            window.showToast("Error connecting to GuardNexa-safety server.", "error");
        }
    }

    async submitRegistrationAndSendOtp() {
        if (!this.validateCurrentStep()) return;

        this.formData = {
            role: this.selectedRole,
            full_name: document.getElementById("wiz-full-name")?.value.trim() || "User",
            phone_number: document.getElementById("wiz-phone")?.value.trim() || "+91 98765 00000",
            email: document.getElementById("wiz-email")?.value.trim() || null,
            age: parseInt(document.getElementById("wiz-age")?.value || "21", 10),
            gender: document.getElementById("wiz-gender")?.value || "Prefer not to say",

            // Medical (Simplified Defaults)
            blood_group: document.getElementById("wiz-blood-group")?.value || "O+",
            allergies: "None",
            medical_notes: "None",

            // Primary Contact
            primary_contact_name: document.getElementById("wiz-contact-name")?.value.trim() || "Primary Guardian",
            primary_contact_phone: document.getElementById("wiz-contact-phone")?.value.trim() || "",
            primary_contact_relationship: document.getElementById("wiz-contact-rel")?.value || "Parent",

            // WhatsApp Number Integration
            parent_whatsapp: document.getElementById("wiz-parent-whatsapp")?.value.trim() || "",

            // Secondary Contact
            secondary_contact_name: document.getElementById("wiz-sec-contact-name")?.value.trim() || null,
            secondary_contact_phone: document.getElementById("wiz-sec-contact-phone")?.value.trim() || null,
            secondary_contact_relationship: document.getElementById("wiz-sec-contact-rel")?.value || null,

            // Home Safe Zone (From Register)
            home_name: document.getElementById("wiz-home-name")?.value.trim() || "Home",
            home_address: document.getElementById("wiz-home-address")?.value.trim() || "",
            home_latitude: (window.sgMobile && window.sgMobile.currentCoords ? window.sgMobile.currentCoords.lat : 13.0827),
            home_longitude: (window.sgMobile && window.sgMobile.currentCoords ? window.sgMobile.currentCoords.lng : 80.2707),
            home_radius_meters: parseFloat(document.getElementById("wiz-home-radius")?.value || "200"),
            wifi_enabled: document.getElementById("wiz-wifi-enabled")?.checked ?? true,

            // Preferences
            low_battery_threshold: parseInt(document.getElementById("wiz-low-battery-thresh")?.value || "10", 10),
            emergency_pin: document.getElementById("wiz-emergency-pin")?.value.trim() || "1234",
            location_sharing_consent: true,
            ble_sharing_consent: true
        };

        const submitBtn = document.getElementById("btn-wiz-send-otp");
        if (submitBtn) submitBtn.innerHTML = `<span>⏳</span> <span>Generating & Sending OTP...</span>`;

        try {
            const res = await fetch("/api/auth/register-and-send-otp", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(this.formData)
            });
            const data = await res.json();
            if (submitBtn) submitBtn.innerHTML = `<span>📨</span> <span>Send Verification OTP</span>`;

            if (data.status === "success") {
                this.currentStep = 5;
                this.renderStep();

                const banner = document.getElementById("wiz-step5-sent-notice");
                if (banner) {
                    banner.classList.remove("hidden");
                    if (data.whatsapp_sent || data.sms_sent) {
                        banner.className = "max-w-xs mx-auto p-3 bg-emerald-950/95 border border-emerald-500 rounded-2xl text-xs text-emerald-300 text-left space-y-1 shadow-xl";
                        banner.innerHTML = `
                            <div class="font-black text-sm">✅ OTP Sent to ${data.phone_number}</div>
                            <div class="text-[11px] text-gray-300">Check your registered WhatsApp / SMS messages and enter the 6-digit code below.</div>
                        `;
                    } else {
                        banner.className = "max-w-xs mx-auto p-3 bg-amber-950/95 border border-amber-500 rounded-2xl text-xs text-amber-200 text-left space-y-1 shadow-xl";
                        banner.innerHTML = `
                            <div class="font-black text-sm">⚠️ Gateway Keys Needed for Live Delivery</div>
                            <div class="text-[11px] text-amber-100/90">OTP generated for <b>${data.phone_number}</b>. Configure Twilio / Meta WhatsApp API keys in <code>.env</code> or Vercel to deliver OTPs directly to mobile.</div>
                        `;
                    }
                }
                const otpInput = document.getElementById("wiz-otp-code");
                if (otpInput) {
                    otpInput.value = "";
                    otpInput.focus();
                }
                window.showToast(data.message || `📩 Verification OTP sent to ${data.phone_number}`, "success");
            } else {
                window.showToast(`Error sending OTP: ${data.detail || 'Please check your inputs'}`, "error");
            }
        } catch (e) {
            console.error("Registration error:", e);
            if (submitBtn) submitBtn.innerHTML = `<span>📨</span> <span>Send Verification OTP</span>`;
            window.showToast("Failed to submit details to GuardNexa-safety server.", "error");
        }
    }

    async verifyOtpAndActivate() {
        const otpInput = document.getElementById("wiz-otp-code");
        const code = otpInput ? otpInput.value.trim() : "";

        if (code.length !== 6) {
            window.showToast("Please enter the 6-digit OTP sent to your registered WhatsApp / mobile number.", "warning");
            return;
        }

        const phone = (this.formData && this.formData.phone_number)
            ? this.formData.phone_number
            : (document.getElementById("wiz-step5-phone")?.value.trim() || document.getElementById("wiz-phone")?.value.trim() || "");

        const btn = document.getElementById("btn-wiz-verify-activate");
        if (btn) btn.innerHTML = `<span>⏳</span> <span>Activating Profile...</span>`;

        try {
            const res = await fetch("/api/auth/verify-and-activate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    phone_number: phone,
                    otp_code: code
                })
            });
            const data = await res.json();
            if (btn) btn.innerHTML = `<span>🎉</span> <span>Verify & Activate Profile</span>`;

            if (data.status === "success") {
                this.currentUser = data.user;
                localStorage.setItem("safegrid_custom_user", JSON.stringify(data.user));
                if (data.access_token) {
                    localStorage.setItem("safegrid_token", data.access_token);
                }
                this.applyUserSession(data.user);

                // Allow closing modal now that gate is satisfied
                const closeBtn = document.getElementById("btn-close-wiz-modal");
                if (closeBtn) closeBtn.classList.remove("hidden");
                const modal = document.getElementById("onboarding-wizard-modal");
                if (modal) modal.classList.add("hidden");

                window.showToast(`🎉 Welcome to GuardNexa-safety, ${data.user.full_name}! Shield Activated.`, "success", 4000);

                // Sync mobile / parent / map / admin controllers with new user session
                if (window.sgMobile && data.user.role === "USER") {
                    window.sgMobile.userId = data.user.id;
                    window.sgMobile.userName = data.user.full_name;
                    window.sgMobile.sendHeartbeat();
                }
                if (window.sgParent) {
                    if (data.user.role === "PARENT") {
                        window.sgParent.parentId = data.user.id;
                        window.sgParent.resolveLinkedChild().then(() => {
                            window.sgParent.fetchFullStatus();
                            window.sgParent.fetchAlerts();
                            window.sgParent.fetchTimeline();
                        });
                    } else {
                        window.sgParent.targetUserId = data.user.id;
                    }
                }
                if (window.sgMap) {
                    window.sgMap.loadZones();
                    window.sgMap.loadHistory();
                }
                if (window.sgAdmin) {
                    window.sgAdmin.init();
                }
                if (window.sgApp) {
                    window.sgApp.switchTab(data.user.role === "PARENT" ? "parent" : "mobile");
                }
            } else {
                window.showToast(`Verification failed: ${data.detail || 'Invalid OTP code'}`, "error");
            }
        } catch (e) {
            console.error("Verification error:", e);
            if (btn) btn.innerHTML = `<span>🎉</span> <span>Verify & Activate Profile</span>`;
            window.showToast("Error communicating with GuardNexa-safety verification server.", "error");
        }
    }

    showSmsToast() {
        // Intentionally disabled: OTP must never be shown inside the portal UI.
    }

    applyUserSession(user) {
        const badgeCont = document.getElementById("header-user-session-badge");
        if (badgeCont) {
            badgeCont.innerHTML = `
                <div class="flex items-center space-x-2 bg-gray-800/90 border border-gray-700 px-3 py-1 rounded-xl text-xs">
                    <span class="w-2 h-2 rounded-full bg-emerald-400"></span>
                    <span class="font-bold text-white">${user.full_name}</span>
                    <span class="text-[10px] px-1.5 py-0.2 bg-indigo-600/40 text-indigo-300 rounded font-mono">${user.role}</span>
                    <button onclick="window.sgWizard.logout()" class="text-[11px] text-red-400 hover:text-red-300 font-bold ml-1 hover:underline">
                        Logout
                    </button>
                </div>
            `;
        }

        const phoneNameEl = document.getElementById("mobile-user-name-title");
        if (phoneNameEl) phoneNameEl.innerText = `${user.full_name}'s Device`;

        const parentWardEl = document.getElementById("parent-monitored-ward-name");
        if (parentWardEl) parentWardEl.innerText = user.primary_contact || user.full_name;
    }

    logout() {
        if (confirm("Are you sure you want to sign out? GuardNexa-safety will lock until signed in again.")) {
            localStorage.removeItem("safegrid_custom_user");
            localStorage.removeItem("safegrid_session");
            localStorage.removeItem("safegrid_token");
            location.reload();
        }
    }

    initRealBatterySync() {
        if ('getBattery' in navigator) {
            navigator.getBattery().then(battery => {
                const updateBat = () => {
                    const level = Math.round(battery.level * 100);
                    const isCharging = battery.charging;
                    if (window.sgMobile) {
                        window.sgMobile.battery = level;
                        window.sgMobile.isCharging = isCharging;
                        window.sgMobile.updateSensorInputs();
                        window.sgMobile.renderMobileUI();
                    }
                };
                updateBat();
                battery.addEventListener('levelchange', updateBat);
                battery.addEventListener('chargingchange', updateBat);
            }).catch(() => {});
        }
    }

    async linkFamilyMember() {
        const childPhone = prompt("Enter your child's registered GuardNexa-safety mobile number:", "+91 ");
        if (!childPhone) return;

        try {
            const res = await fetch("/api/auth/link-family", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    parent_id: this.currentUser ? this.currentUser.id : "parent_rajesh",
                    child_phone: childPhone
                })
            });
            const data = await res.json();
            if (data.status === "success") {
                window.showToast(`🟢 Connected! Linked successfully with ${data.child.full_name}. You can now monitor live status.`, "success", 4000);
                if (window.sgParent) window.sgParent.fetchFullStatus();
            } else {
                window.showToast(`Linking failed: ${data.detail}`, "error");
            }
        } catch (e) {
            console.error("Link error:", e);
        }
    }
}

window.sgWizard = new SafeGridOnboardingWizard();
