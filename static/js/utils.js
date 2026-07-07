// MobileSupport AI Shared Utilities Module

// 1. Toast Notification System
function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  
  // Custom icons based on toast alert type
  let icon = '<i class="fa-solid fa-circle-info"></i>';
  if (type === "success") icon = '<i class="fa-solid fa-circle-check"></i>';
  if (type === "error") icon = '<i class="fa-solid fa-circle-exclamation"></i>';
  if (type === "warning") icon = '<i class="fa-solid fa-triangle-exclamation"></i>';

  toast.innerHTML = `
    ${icon}
    <span>${message}</span>
  `;

  container.appendChild(toast);

  // Auto-remove after 4 seconds with fade-out animation
  setTimeout(() => {
    toast.classList.add("hide");
    toast.addEventListener("animationend", () => {
      toast.remove();
    });
  }, 4000);
}

// Network Online/Offline Listeners
window.addEventListener("online", () => showToast("Network Connection Restored.", "success"));
window.addEventListener("offline", () => showToast("No Internet Connection detected. Offline Mode.", "error"));

// 2. HTML Confirm Modal Dialog Override
function showConfirm(title, message, onConfirm, onCancel = null) {
  const modal = document.getElementById("customModal");
  const modalTitle = document.getElementById("modalTitle");
  const modalBody = document.getElementById("modalBody");
  const confirmBtn = document.getElementById("modalConfirmBtn");
  const cancelBtn = document.getElementById("modalCancelBtn");

  if (!modal) return;

  modalTitle.textContent = title;
  modalBody.textContent = message;
  modal.style.display = "flex";

  // Single-use event triggers
  const executeConfirm = () => {
    modal.style.display = "none";
    cleanup();
    if (onConfirm) onConfirm();
  };

  const executeCancel = () => {
    modal.style.display = "none";
    cleanup();
    if (onCancel) onCancel();
  };

  const cleanup = () => {
    confirmBtn.removeEventListener("click", executeConfirm);
    cancelBtn.removeEventListener("click", executeCancel);
  };

  confirmBtn.addEventListener("click", executeConfirm);
  cancelBtn.addEventListener("click", executeCancel);
}

// 3. Clipboard Copy System
function copyToClipboard(text, label = "ID") {
  if (!navigator.clipboard) {
    // Fallback if security restrictions block navigator clipboard
    const textarea = document.createElement("textarea");
    textarea.value = text;
    document.body.appendChild(textarea);
    textarea.select();
    try {
      document.execCommand("copy");
      showToast(`${label} copied to clipboard successfully.`, "success");
    } catch (e) {
      showToast(`Copy failed. Please copy manually.`, "error");
    }
    document.body.removeChild(textarea);
    return;
  }

  navigator.clipboard.writeText(text)
    .then(() => {
      showToast(`${label} copied to clipboard successfully.`, "success");
    })
    .catch(() => {
      showToast(`Clipboard write blocked.`, "error");
    });
}

// 4. Time and Date Formatters
function formatTimestamp(dateString) {
  if (!dateString) return "Never";
  try {
    const d = new Date(dateString);
    if (isNaN(d.getTime())) return dateString;
    
    // Check if time is today
    const now = new Date();
    const isToday = d.getDate() === now.getDate() && 
                    d.getMonth() === now.getMonth() && 
                    d.getFullYear() === now.getFullYear();

    const options = { hour: '2-digit', minute: '2-digit' };
    if (!isToday) {
      options.month = 'short';
      options.day = 'numeric';
    }
    return d.toLocaleTimeString([], options);
  } catch (e) {
    return dateString;
  }
}

// 5. Bearer Headers Builder for Admin access
function getAuthHeaders() {
  const token = localStorage.getItem("adminToken");
  if (!token) return {};
  return {
    "Authorization": `Bearer ${token}`,
    "Content-Type": "application/json"
  };
}

// 6. Generic Debouncer helper
function debounce(func, delay = 300) {
  let timer;
  return function (...args) {
    clearTimeout(timer);
    timer = setTimeout(() => func.apply(this, args), delay);
  };
}
