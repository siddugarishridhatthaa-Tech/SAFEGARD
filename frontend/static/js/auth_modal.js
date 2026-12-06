/**
 * GuardNexa-safety - Dual-Role (Parent & Son) Onboarding & OTP Verification Flow
 */
class SafeGridAuthModal {
    constructor() {
        this.currentStep = 1; // 1: Role, 2: Details, 3: OTP
        this.selectedRole = "PARENT"; // PARENT or USER (Son)
        this.formData = {
            fullName: "",
            phone: "",
            email: "",
            linkedPhone: ""
        };
        this.currentUser = JSON.parse(localStorage.getItem("safegrid_session") || "null") || {
            id: "user_siddhu",
            full_name: "Siddhu (Son)",
            role: "USER",
            phone_number: "+91 7010569306"
        };

        this.init();
    }

    init() {
        this.renderUserBadge();
    }

    openAuthModal(initialRole = "PARENT") {
        this.selectedRole = initialRole;
        this.currentStep = 2; // jump to details
        this.showModal();
        this.renderForm();
    }

    showModal() {
        const modal = document.getElementById("auth-onboarding-modal");
        if (modal) modal.classList.remove("hidden");
    }

    closeModal() {
        const modal = document.getElementById("auth-onboarding-modal");
        if (modal) modal.classList.add("hidden");
    }

    setRole(role) {
        this.selectedRole = role;
        this.currentStep = 2;
        this.renderForm();
    }

    renderForm() {
        const titleEl = document.getElementById("auth-modal-title");
        const subtitleEl = document.getElementById("auth-modal-subtitle");
        const roleBtnParent = document.getElementById("auth-role-btn-parent");
        const roleBtnSon = document.getElementById("auth-role-btn-son");
        const stepDetails = document.getElementById("auth-step-details");
        const stepOtp = document.getElementById("auth-step-otp");
        const linkedLabel = document.getElementById("auth-linked-phone-label");

        if (roleBtnParent && roleBtnSon) {
            roleBtnParent.classList.toggle("ring-2", this.selectedRole === "PARENT");
            roleBtnParent.classList.toggle("ring-indigo-500", this.selectedRole === "PARENT");
            roleBtnParent.classList.toggle("bg-gray-800", this.selectedRole === "PARENT");

            roleBtnSon.classList.toggle("ring-2", this.selectedRole === "USER");
            roleBtnSon.classList.toggle("ring-indigo-500", this.selectedRole === "USER");
            roleBtnSon.classList.toggle("bg-gray-800", this.selectedRole === "USER");
        }

        if (this.selectedRole === "PARENT") {
            if (titleEl) titleEl.innerText = "👨‍👩‍👧 Parent / Guardian Registration";
            if (subtitleEl) subtitleEl.innerText = "Monitor your child's safety, view live/last known GPS, and receive emergency SOS alerts.";
            if (linkedLabel) linkedLabel.innerText = "Child's Mobile Number (To Link)";
        } else {
            if (titleEl) titleEl.innerText = "📱 Son / Ward Device Registration";
            if (subtitleEl) subtitleEl.innerText = "Share real-time GPS telemetry with parents and access 3-second SOS Panic protection.";
            if (linkedLabel) linkedLabel.innerText = "Parent's Mobile Number (For Emergencies)";
        }

        if (this.currentStep === 2) {
            if (stepDetails) stepDetails.classList.remove("hidden");
            if (stepOtp) stepOtp.classList.add("hidden");
        } else if (this.currentStep === 3) {
            if (stepDetails) stepDetails.classList.add("hidden");
            if (stepOtp) stepOtp.classList.remove("hidden");
        }
    }

    async submitDetailsAndSendOtp() {
        const nameInput = document.getElementById("auth-input-name");
        const phoneInput = document.getElementById("auth-input-phone");
        const emailInput = document.getElementById("auth-input-email");
        const linkedInput = document.getElementById("auth-input-linked");

        if (!nameInput || !phoneInput) return;

        const fullName = nameInput.value.trim();
        const phone = phoneInput.value.trim();
        const email = emailInput ? emailInput.value.trim() : "";
        const linkedPhone = linkedInput ? linkedInput.value.trim() : "";

        if (!fullName || !phone) {
            window.showToast("Please provide your full name and mobile number.", "warning");
            return;
        }

        this.formData = { fullName, phone, email, linkedPhone };

        const sendBtn = document.getElementById("btn-submit-send-otp");
        if (sendBtn) sendBtn.innerHTML = `<span>⏳</span> <span>Sending OTP...</span>`;

        try {
            const res = await fetch("/api/auth/send-otp", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    full_name: fullName,
                    phone_number: phone,
                    email: email,
                    role: this.selectedRole,
                    linked_phone: linkedPhone
                })
            });

            const data = await res.json();
            if (sendBtn) sendBtn.innerHTML = `<span>📨</span> <span>Send OTP to Mobile</span>`;

            if (data.status === "success") {
                this.currentStep = 3;
                this.renderForm();

                // Display Simulated SMS Toast Notification
                this.showSmsToast(data.phone_number, data.otp_preview, data.role_label);

                const otpInput = document.getElementById("auth-input-otp");
                if (otpInput) {
                    otpInput.value = data.otp_preview; // autofill for instant testing
                }
                window.showToast(`📩 OTP code sent to ${data.phone_number}`, "success");
            } else {
                window.showToast(`Failed to send OTP: ${data.detail || 'Unknown error'}`, "error");
            }
        } catch (e) {
            console.error("OTP send error:", e);
            if (sendBtn) sendBtn.innerHTML = `<span>📨</span> <span>Send OTP to Mobile</span>`;
            window.showToast("Failed to connect to OTP verification service.", "error");
        }
    }

    async verifyOtp() {
        const otpInput = document.getElementById("auth-input-otp");
        if (!otpInput) return;

        const otpCode = otpInput.value.trim();
        if (!otpCode || otpCode.length < 6) {
            window.showToast("Please enter the 6-digit OTP code received on your phone.", "warning");
            return;
        }

        const verifyBtn = document.getElementById("btn-submit-verify-otp");
        if (verifyBtn) verifyBtn.innerHTML = `<span>⏳</span> <span>Verifying OTP...</span>`;

        try {
            const res = await fetch("/api/auth/verify-otp", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    phone_number: this.formData.phone,
                    otp_code: otpCode
                })
            });

            const data = await res.json();
            if (verifyBtn) verifyBtn.innerHTML = `<span>✅</span> <span>Verify & Access GuardNexa-safety</span>`;

            if (data.status === "success") {
                this.currentUser = data.user;
                localStorage.setItem("safegrid_session", JSON.stringify(data.user));
                this.renderUserBadge();
                this.closeModal();

                window.showToast(`🎉 Welcome to GuardNexa-safety, ${data.user.full_name}!`, "success", 4000);

                // Auto switch tab to appropriate view
                if (window.sgApp) {
                    if (data.user.role === "PARENT") {
                        window.sgApp.switchTab("parent");
                    } else {
                        window.sgApp.switchTab("mobile");
                    }
                }
            } else {
                window.showToast(`OTP Verification Failed: ${data.detail || 'Invalid code'}`, "error");
            }
        } catch (e) {
            console.error("Verification error:", e);
            if (verifyBtn) verifyBtn.innerHTML = `<span>✅</span> <span>Verify & Access GuardNexa-safety</span>`;
            window.showToast("Failed to verify OTP.", "error");
        }
    }

    showSmsToast(phone, otp, role) {
        const toast = document.getElementById("simulated-sms-toast");
        const msg = document.getElementById("simulated-sms-text");
        if (toast && msg) {
            msg.innerHTML = `<b>📱 GuardNexa-safety SMS Gateway</b> to <i>${phone}</i>:<br><span class="font-mono text-emerald-400 font-black text-sm">Your verification OTP is ${otp}</span>. Valid for 10 mins. (${role})`;
            toast.classList.remove("hidden");
            setTimeout(() => {
                toast.classList.add("hidden");
            }, 12000);
        }
    }

    renderUserBadge() {
        const badge = document.getElementById("header-user-session-badge");
        if (!badge) return;

        if (this.currentUser) {
            const isParent = this.currentUser.role === "PARENT";
            badge.innerHTML = `
                <div class="flex items-center space-x-2 bg-gray-900 border border-gray-700 px-3 py-1 rounded-xl text-xs">
                    <span class="text-base">${isParent ? '👨‍👩‍👧' : '📱'}</span>
                    <div>
                        <div class="font-bold text-white leading-none">${this.currentUser.full_name}</div>
                        <div class="text-[10px] text-gray-400 font-mono">${isParent ? 'Guardian Session' : 'Ward Device'}</div>
                    </div>
                    <button onclick="window.sgAuth.openAuthModal()" class="ml-1 text-[10px] text-indigo-400 hover:text-indigo-300 font-bold underline">
                        Switch
                    </button>
                </div>
            `;
        }
    }
}

window.sgAuth = new SafeGridAuthModal();
