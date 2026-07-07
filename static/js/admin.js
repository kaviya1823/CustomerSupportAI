// MobileSupport AI Administrative Workspace Logic

let ticketsCache = [];
let selectedTicketId = null;
let activeTab = "dashboard";
let pollingInterval = null;

// Initial checks on page load
window.onload = () => {
  const token = localStorage.getItem("adminToken");
  const user = localStorage.getItem("adminUser") || "admin";

  // Redirect to login if token is missing
  if (!token) {
    window.location.href = "/login.html";
    return;
  }

  // Display user details
  document.getElementById("profileUsername").textContent = user;
  document.getElementById("profileLetter").textContent = user.charAt(0).toUpperCase();

  // Attach search and filter event listeners
  const searchInput = document.getElementById("searchInput");
  if (searchInput) {
    searchInput.addEventListener("input", debounce(filterTicketsTable, 300));
  }

  const filters = ["priorityFilter", "categoryFilter", "sentimentFilter", "agentFilter", "startDate", "endDate"];
  filters.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("change", filterTicketsTable);
  });

  // Load dashboard view initially
  switchAdminTab("dashboard");

  // Run first synchronization fetch
  pollAdminData();

  // Establish 5s intervals
  pollingInterval = setInterval(pollAdminData, 5000);
};

// Sync queue status, dashboard volumes, and analytics
async function pollAdminData() {
  const syncIcon = document.getElementById("syncIcon");
  const syncText = document.getElementById("syncText");
  if (syncIcon) syncIcon.classList.add("spinning");
  if (syncText) syncText.textContent = "Syncing...";

  try {
    await fetchTicketsData();
    await fetchDashboardMetrics();

    // If active tab is analytics, reload stats
    if (activeTab === "analytics") {
      await fetchAnalyticsData();
    }

    if (syncText) syncText.textContent = `Last sync: ${new Date().toLocaleTimeString()}`;
  } catch (err) {
    if (syncText) syncText.textContent = "Offline/Connection Error";
    console.error("Dashboard synchronization error:", err);
  } finally {
    if (syncIcon) {
      setTimeout(() => syncIcon.classList.remove("spinning"), 500);
    }
  }
}

// Manual force refresh
async function forceSyncQueue() {
  showToast("Synchronizing dashboard data...", "info");
  await pollAdminData();
}

// Switch Sidebar tabs view
function switchAdminTab(tabName) {
  activeTab = tabName;

  // Highlight active item
  const navItems = document.querySelectorAll(".admin-nav-item");
  navItems.forEach(item => {
    if (item.id === `nav-${tabName}`) {
      item.classList.add("active");
    } else {
      item.classList.remove("active");
    }
  });

  // Toggle view elements
  const dashSec = document.getElementById("view-dashboard");
  const queueSec = document.getElementById("view-queue");
  const analSec = document.getElementById("view-analytics");

  dashSec.style.display = "none";
  queueSec.style.display = "none";
  analSec.style.display = "none";

  if (tabName === "dashboard") {
    dashSec.style.display = "flex";
  } else if (tabName === "analytics") {
    analSec.style.display = "flex";
    fetchAnalyticsData(); // Lazy load analytics
  } else {
    // Tab represents queue status
    queueSec.style.display = "flex";
    const titleEl = document.getElementById("queueViewTitle");
    titleEl.textContent = `${tabName.charAt(0).toUpperCase() + tabName.slice(1)} Tickets Queue`;
    filterTicketsTable();
  }
}

// Fetch all escalated tickets list
async function fetchTicketsData() {
  const headers = getAuthHeaders();
  if (!headers.Authorization) return;

  try {
    const res = await fetch("/api/tickets/all", { headers });
    
    if (res.status === 401 || res.status === 403) {
      // Authorization expired
      localStorage.removeItem("adminToken");
      window.location.href = "/login.html";
      return;
    }

    if (!res.ok) throw new Error("Database fetch fail");

    const data = await res.json();
    ticketsCache = data || [];
    
    // Update Sidebar Badge counts
    updateSidebarCounts();

    // Redraw table if queue tab is active
    if (activeTab !== "dashboard" && activeTab !== "analytics") {
      renderTicketsTable();
    }
  } catch (err) {
    console.error(err);
  }
}

// Render counts on Sidebar
function updateSidebarCounts() {
  const counts = {
    pending: 0,
    assigned: 0,
    inprogress: 0,
    resolved: 0,
    closed: 0
  };

  ticketsCache.forEach(t => {
    const status = t.status.toLowerCase();
    if (status === "pending") counts.pending++;
    if (status === "in progress") counts.inprogress++;
    if (status === "resolved") counts.resolved++;
    if (status === "closed") counts.closed++;
    if (t.assigned_agent) counts.assigned++;
  });

  document.getElementById("count-pending").textContent = counts.pending;
  document.getElementById("count-assigned").textContent = counts.assigned;
  document.getElementById("count-inprogress").textContent = counts.inprogress;
  document.getElementById("count-resolved").textContent = counts.resolved;
  document.getElementById("count-closed").textContent = counts.closed;
}

// Fetch dashboard values
async function fetchDashboardMetrics() {
  const headers = getAuthHeaders();
  if (!headers.Authorization) return;

  try {
    const res = await fetch("/api/analytics", { headers });
    if (!res.ok) return;

    const data = await res.json();

    // Update Dashboard metric counts
    document.getElementById("dashTotal").textContent = data.total_sessions || 0;
    document.getElementById("dashPending").textContent = data.pending_tickets || 0;
    document.getElementById("dashInProgress").textContent = data.inprogress_tickets || 0;
    document.getElementById("dashResolved").textContent = data.resolved_tickets || 0;
    document.getElementById("dashHigh").textContent = data.high_priority_tickets || 0;
    
    // Ratios
    document.getElementById("dashAiRate").textContent = `${Math.round(data.ai_resolution_rate)}%`;
    document.getElementById("dashEscRate").textContent = `${Math.round(data.escalation_rate)}%`;
    document.getElementById("dashAvgRating").textContent = `${(data.average_customer_rating || 5.0).toFixed(1)} / 5`;

    // Populate high priority urgent handovers container
    const urgentCont = document.getElementById("urgentContainer");
    const urgentTickets = ticketsCache.filter(t => t.priority === "High" && t.status !== "Closed" && t.status !== "Resolved");
    
    if (urgentTickets.length === 0) {
      urgentCont.innerHTML = `
        <div class="empty-state" style="padding: 1.5rem 0;">
          <div class="empty-state-icon" style="font-size: 2rem;"><i class="fa-solid fa-square-check" style="color: var(--status-resolved);"></i></div>
          <h4 class="empty-state-title" style="font-size: 0.95rem;">All Clear!</h4>
          <p class="empty-state-desc" style="font-size: 0.82rem;">No pending high priority tickets need urgent handover.</p>
        </div>
      `;
    } else {
      let urgentHTML = '<div style="display: flex; flex-direction: column; gap: 0.75rem;">';
      urgentTickets.forEach(t => {
        urgentHTML += `
          <div class="glass-panel" style="padding: 0.8rem 1.2rem; border-left: 4px solid var(--prio-high); display: flex; justify-content: space-between; align-items: center; border-radius: var(--border-radius-md);">
            <div>
              <strong style="color: var(--prio-high); font-size: 0.9rem;">${t.ticket_id}</strong>
              <span style="font-size: 0.82rem; color: var(--text-secondary); margin-left: 0.5rem;">Category: ${t.category} | Sentiment: ${t.sentiment}</span>
            </div>
            <button class="btn btn-primary" onclick="quickClaimTicket('${t.ticket_id}')" style="padding: 0.4rem 0.8rem; font-size: 0.8rem;">
              Claim Ticket
            </button>
          </div>
        `;
      });
      urgentHTML += '</div>';
      urgentCont.innerHTML = urgentHTML;
    }
  } catch (err) {
    console.error(err);
  }
}

// Quick claim ticket from urgent overview dashboard
async function quickClaimTicket(ticketId) {
  showConfirm("Claim Ticket?", `Do you want to assign ticket ${ticketId} to yourself?`, async () => {
    try {
      const headers = getAuthHeaders();
      const res = await fetch(`/api/tickets/${ticketId}/assign`, {
        method: "POST",
        headers,
        body: JSON.stringify({ assigned_agent: "Admin" })
      });
      if (res.ok) {
        showToast(`Ticket ${ticketId} claimed successfully.`, "success");
        await pollAdminData();
        // Open the claimed ticket in the queue
        switchAdminTab("assigned");
        selectTicket(ticketId);
      } else {
        showToast("Claim ticket failed.", "error");
      }
    } catch (e) {
      showToast("Error connecting to assignment service.", "error");
    }
  });
}

// Filter ticket list cache
function filterTicketsTable() {
  if (activeTab === "dashboard" || activeTab === "analytics") return;

  const searchVal = document.getElementById("searchInput").value.toLowerCase();
  const priorityVal = document.getElementById("priorityFilter").value;
  const categoryVal = document.getElementById("categoryFilter").value;
  const sentimentVal = document.getElementById("sentimentFilter").value;
  const agentVal = document.getElementById("agentFilter").value;
  const startVal = document.getElementById("startDate").value;
  const endVal = document.getElementById("endDate").value;

  const filtered = ticketsCache.filter(t => {
    // 1. Sidebar tab status match
    if (activeTab === "pending" && t.status !== "Pending") return false;
    if (activeTab === "inprogress" && t.status !== "In Progress") return false;
    if (activeTab === "resolved" && t.status !== "Resolved") return false;
    if (activeTab === "closed" && t.status !== "Closed") return false;
    if (activeTab === "assigned" && !t.assigned_agent) return false;

    // 2. Priority dropdown
    if (priorityVal && t.priority !== priorityVal) return false;

    // 3. Category dropdown
    if (categoryVal && t.category !== categoryVal) return false;

    // 4. Sentiment dropdown
    if (sentimentVal && t.sentiment !== sentimentVal) return false;

    // 5. Agent dropdown
    if (agentVal === "Unassigned" && t.assigned_agent) return false;
    if (agentVal === "Admin" && t.assigned_agent !== "Admin") return false;

    // 6. Date limits range
    if (startVal) {
      const ticketDate = new Date(t.created_at).setHours(0,0,0,0);
      const startLimit = new Date(startVal).setHours(0,0,0,0);
      if (ticketDate < startLimit) return false;
    }
    if (endVal) {
      const ticketDate = new Date(t.created_at).setHours(0,0,0,0);
      const endLimit = new Date(endVal).setHours(0,0,0,0);
      if (ticketDate > endLimit) return false;
    }

    // 7. Text searching
    if (searchVal) {
      const idMatch = t.ticket_id.toLowerCase().includes(searchVal);
      const sessMatch = t.session_id.toLowerCase().includes(searchVal);
      const summaryMatch = (t.summary || "").toLowerCase().includes(searchVal);
      if (!idMatch && !sessMatch && !summaryMatch) return false;
    }

    return true;
  });

  renderTicketsTable(filtered);
}

// Render matching rows inside table body
function renderTicketsTable(tickets = null) {
  const list = tickets || ticketsCache;
  const tbody = document.getElementById("ticketTableBody");
  const emptyState = document.getElementById("tableEmptyState");
  if (!tbody) return;

  tbody.innerHTML = "";

  if (list.length === 0) {
    emptyState.style.display = "flex";
    emptyState.innerHTML = `
      <div class="empty-state">
        <div class="empty-state-icon"><i class="fa-solid fa-folder-open"></i></div>
        <h3 class="empty-state-title">No Tickets Found</h3>
        <p class="empty-state-desc">There are no tickets matching the filter parameters or search terms.</p>
      </div>
    `;
    return;
  }

  emptyState.style.display = "none";

  list.forEach(t => {
    const tr = document.createElement("tr");
    tr.className = `ticket-row ${selectedTicketId === t.ticket_id ? 'selected' : ''}`;
    tr.onclick = () => selectTicket(t.ticket_id);

    tr.innerHTML = `
      <td data-label="Ticket ID"><strong>${t.ticket_id}</strong></td>
      <td data-label="Category">${t.category.charAt(0).toUpperCase() + t.category.slice(1)}</td>
      <td data-label="Priority"><span class="badge badge-prio-${t.priority.toLowerCase()}">${t.priority}</span></td>
      <td data-label="Sentiment"><span class="badge" style="background:#f1f5f9; color:#475569;">${t.sentiment}</span></td>
      <td data-label="Agent">${t.assigned_agent || "Unassigned"}</td>
      <td data-label="Created">${formatTimestamp(t.created_at)}</td>
    `;
    tbody.appendChild(tr);
  });
}

// Select a ticket to display metadata panel
async function selectTicket(ticketId) {
  selectedTicketId = ticketId;
  
  // Highlight row selection
  renderTicketsTable();

  const headers = getAuthHeaders();
  try {
    const res = await fetch(`/api/tickets/${ticketId}`, { headers });
    if (!res.ok) throw new Error("Load details error");

    const t = await res.json();
    
    // Hide details placeholder and show detail panel
    document.getElementById("ticketDetailPlaceholder").style.display = "none";
    document.getElementById("ticketDetailPanel").style.display = "flex";

    // Update panel text content
    document.getElementById("detailTicketId").textContent = t.ticket_id;
    document.getElementById("detailSessionId").textContent = t.session_id;
    document.getElementById("detailCategory").textContent = t.category;
    document.getElementById("detailAssigned").textContent = t.assigned_agent || "Unassigned";
    document.getElementById("detailSummary").textContent = t.summary || "No AI Summary generated.";
    
    // Priority badge
    const prioEl = document.getElementById("detailPriority");
    prioEl.textContent = t.priority;
    prioEl.className = "badge";
    prioEl.classList.add(`badge-prio-${t.priority.toLowerCase()}`);

    // Sentiment badge
    document.getElementById("detailSentiment").textContent = t.sentiment;

    // Status badge
    const statusEl = document.getElementById("detailStatusBadge");
    statusEl.textContent = t.status;
    statusEl.className = "badge";
    if (t.status === "Pending") statusEl.classList.add("badge-status-pending");
    if (t.status === "In Progress") statusEl.classList.add("badge-status-inprogress");
    if (t.status === "Resolved") statusEl.classList.add("badge-status-resolved");
    if (t.status === "Closed") statusEl.classList.add("badge-status-closed");

    // Timeline chronological visual logs compiler
    compileEventTimeline(t);

    // Chat timeline transcript bubbles
    let transcript = [];
    try {
      transcript = JSON.parse(t.transcript);
    } catch(e) {
      transcript = [];
    }

    const chatCont = document.getElementById("detailChatTimeline");
    chatCont.innerHTML = "";

    if (transcript.length === 0) {
      chatCont.innerHTML = '<p style="color:var(--text-tertiary); font-size:0.85rem; text-align:center;">No history recorded.</p>';
    } else {
      transcript.forEach(msg => {
        const bubble = document.createElement("div");
        let roleClass = "assistant";
        if (msg.role === "user" || msg.role === "customer") roleClass = "user";
        if (msg.role === "human_agent") roleClass = "human_agent";
        
        bubble.className = `chat-msg ${roleClass}`;
        
        let avHTML = '<i class="fa-solid fa-robot"></i>';
        if (roleClass === "user") avHTML = '<i class="fa-solid fa-user"></i>';
        if (roleClass === "human_agent") avHTML = '<i class="fa-solid fa-user-tie"></i>';

        bubble.innerHTML = `
          <div class="avatar">${avHTML}</div>
          <div class="msg-content-wrapper">
            <div class="chat-msg-bubble">${msg.content}</div>
          </div>
        `;
        chatCont.appendChild(bubble);
      });
    }
  } catch (err) {
    showToast("Failed to retrieve ticket metadata details.", "error");
  }
}

// Compile Event Chronology logs
function compileEventTimeline(ticket) {
  const listEl = document.getElementById("detailTimeline");
  listEl.innerHTML = "";

  const events = [];
  
  // 1. Ticket Created
  events.push({
    title: "Support Ticket Created in SQLite",
    time: formatTimestamp(ticket.created_at),
    active: true
  });

  // 2. Chat Escalation
  events.push({
    title: "Escalated to Human Support Queue",
    time: formatTimestamp(ticket.created_at),
    active: true
  });

  // 3. Claims Assignee
  if (ticket.assigned_agent) {
    events.push({
      title: `Claimed by Agent: ${ticket.assigned_agent}`,
      time: formatTimestamp(ticket.updated_at),
      active: true
    });
  }

  // 4. Human replies
  let tr = [];
  try { tr = JSON.parse(ticket.transcript); } catch(e) {}
  const agentReplies = tr.filter(m => m.role === "human_agent");
  if (agentReplies.length > 0) {
    events.push({
      title: `${agentReplies.length} Support Reply Sent`,
      time: "Timeline update active",
      active: true
    });
  }

  // 5. Resolution / Closing
  if (ticket.status === "Resolved") {
    events.push({
      title: "Case Resolved. Feedback survey sent.",
      time: formatTimestamp(ticket.updated_at),
      active: true
    });
  } else if (ticket.status === "Closed") {
    events.push({
      title: "Ticket Archived and Closed.",
      time: formatTimestamp(ticket.updated_at),
      active: true
    });
  }

  // Render list
  events.forEach(ev => {
    const el = document.createElement("div");
    el.className = `timeline-event ${ev.active ? 'active' : ''}`;
    el.innerHTML = `
      <div class="timeline-event-title">${ev.title}</div>
      <div class="timeline-event-time">${ev.time}</div>
    `;
    listEl.appendChild(el);
  });
}

// Assign selected ticket to current admin
function confirmAssignToMe() {
  if (!selectedTicketId) return;
  showConfirm(
    "Claim Ticket?",
    `Do you want to assign ticket ${selectedTicketId} to yourself?`,
    async () => {
      try {
        const headers = getAuthHeaders();
        const res = await fetch(`/api/tickets/${selectedTicketId}/assign`, {
          method: "POST",
          headers,
          body: JSON.stringify({ assigned_agent: "Admin" })
        });
        if (res.ok) {
          showToast("Ticket successfully assigned to your queue.", "success");
          await pollAdminData();
          await selectTicket(selectedTicketId);
        } else {
          showToast("Claiming ticket failed.", "error");
        }
      } catch (e) {
        showToast("Database update error.", "error");
      }
    }
  );
}

// Confirm message reply before post
function confirmSendReply() {
  const replyBox = document.getElementById("replyText");
  const text = replyBox.value.trim();
  if (!text) {
    showToast("Reply text box is empty.", "warning");
    return;
  }

  showConfirm(
    "Send Response?",
    "Do you want to submit this support message? It will sync instantly to the customer portal chat window.",
    async () => {
      try {
        const headers = getAuthHeaders();
        const res = await fetch(`/api/tickets/${selectedTicketId}/reply`, {
          method: "POST",
          headers,
          body: JSON.stringify({ reply: text })
        });

        if (res.ok) {
          showToast("Response sent successfully.", "success");
          replyBox.value = "";
          await pollAdminData();
          await selectTicket(selectedTicketId);
        } else {
          showToast("Failed to deliver reply.", "error");
        }
      } catch(e) {
        showToast("Error connecting to response service.", "error");
      }
    }
  );
}

// Change Ticket status
function confirmUpdateStatus(status) {
  if (!selectedTicketId) return;
  showConfirm(
    `Change status to ${status}?`,
    `Are you sure you want to mark ticket ${selectedTicketId} as ${status}? This will update the customer session.`,
    async () => {
      try {
        const headers = getAuthHeaders();
        const res = await fetch(`/api/tickets/${selectedTicketId}/status`, {
          method: "POST",
          headers,
          body: JSON.stringify({ status })
        });
        if (res.ok) {
          showToast(`Ticket marked as ${status} successfully.`, "success");
          await pollAdminData();
          await selectTicket(selectedTicketId);
        } else {
          showToast("Status change failed.", "error");
        }
      } catch(e) {
        showToast("Error connecting to status service.", "error");
      }
    }
  );
}

// Plain text Conversation exporter (.txt file download)
function exportConversationTranscript() {
  if (!selectedTicketId) return;

  const t = ticketsCache.find(x => x.ticket_id === selectedTicketId);
  if (!t) return;

  let transcript = [];
  try { transcript = JSON.parse(t.transcript); } catch(e) {}

  let txt = `==================================================\n`;
  txt += `SUPPORT CONVERSATION TRANSCRIPT EXPORT\n`;
  txt += `==================================================\n`;
  txt += `Ticket ID:        ${t.ticket_id}\n`;
  txt += `Session ID:       ${t.session_id}\n`;
  txt += `Status:           ${t.status}\n`;
  txt += `Category:         ${t.category.toUpperCase()}\n`;
  txt += `Priority:         ${t.priority}\n`;
  txt += `Sentiment:        ${t.sentiment}\n`;
  txt += `Assigned Agent:   ${t.assigned_agent || "Unassigned"}\n`;
  txt += `Created At:       ${t.created_at}\n\n`;
  txt += `AI SUMMARY:\n`;
  txt += `${t.summary || "No summary available."}\n\n`;
  txt += `==================================================\n`;
  txt += `CONVERSATION LOGS:\n`;
  txt += `==================================================\n`;

  transcript.forEach(msg => {
    let sender = "CUSTOMER";
    if (msg.role === "assistant") sender = "AI ASSISTANT";
    if (msg.role === "human_agent") sender = "SUPPORT OPERATOR";

    txt += `[${sender}]:\n${msg.content}\n`;
    txt += `--------------------------------------------------\n`;
  });

  // Construct Download file payload
  const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `Support_Transcript_${t.ticket_id}.txt`;
  document.body.appendChild(a);
  a.click();
  
  // Cleanup
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  showToast(`Transcript exported for ticket ${t.ticket_id}.`, "success");
}

// Fetch Analytics metrics
async function fetchAnalyticsData() {
  const headers = getAuthHeaders();
  if (!headers.Authorization) return;

  try {
    const res = await fetch("/api/analytics", { headers });
    if (!res.ok) return;

    const data = await res.json();
    
    // Update Analytics Tab KPI Ratios
    document.getElementById("analAiRate").textContent = `${Math.round(data.ai_resolution_rate)}%`;
    document.getElementById("analEscRate").textContent = `${Math.round(data.escalation_rate)}%`;
    document.getElementById("analAvgRating").textContent = `${(data.average_customer_rating || 5.0).toFixed(1)} / 5`;
    
    // Avg resolution time formatted
    const minutes = Math.round(data.average_resolution_time_seconds / 60);
    document.getElementById("analAvgTime").textContent = `${minutes}m`;

    // Lazy load Chart.js canvases renders
    if (typeof renderAnalyticsCharts === "function") {
      renderAnalyticsCharts(data);
    }
  } catch (err) {
    console.error(err);
  }
}

// Confirm Logout Dialog
function confirmLogout() {
  showConfirm(
    "Sign Out?",
    "Are you sure you want to exit the administrative dashboard workspace?",
    () => {
      localStorage.removeItem("adminToken");
      localStorage.removeItem("adminUser");
      showToast("Signed out. Redirecting...", "success");
      setTimeout(() => {
        window.location.href = "/login.html";
      }, 1000);
    }
  );
}

// Copy detail metadata
function copyDetailId(elementId, label) {
  const val = document.getElementById(elementId).textContent;
  copyToClipboard(val, label);
}
