// MobileSupport AI Administrative Authentication

/**
 * Handles the login submission process.
 * @param {Event} event - Submit event payload.
 */
async function handleLogin(event) {
  event.preventDefault();
  
  const userEl = document.getElementById("username");
  const passEl = document.getElementById("password");
  if (!userEl || !passEl) return;

  const username = userEl.value.trim();
  const password = passEl.value;

  try {
    const response = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });

    if (!response.ok) {
      throw new Error(`Authentication server returned error: ${response.status}`);
    }

    const data = await response.json();
    if (data.success) {
      // Save administrative access token
      localStorage.setItem("adminToken", data.token);
      localStorage.setItem("adminUser", username);
      showToast("Access Authorized. Redirecting to workspace...", "success");
      
      setTimeout(() => {
        window.location.href = "/admin.html";
      }, 1200);
    } else {
      showToast(data.message || "Invalid administrative credentials.", "error");
    }
  } catch (error) {
    console.error("Login failure event:", error);
    showToast("Server connection error during authorization request.", "error");
  }
}
