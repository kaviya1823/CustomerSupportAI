// MobileSupport AI Customer Support Portal Logic

let sessionId = "";
let ticketId = null;
let currentStatus = "Active";
let voiceMode = false;
let selectedStars = 5;
let isResolvedFlag = true;
let chatLength = 0;

// Initialize customer chat on load
window.onload = async () => {
  // Load or generate unique session ID
  sessionId = localStorage.getItem("custSessionId");
  if (!sessionId) {
    sessionId = generateUUID();
    localStorage.setItem("custSessionId", sessionId);
  }

  // Set visual elements
  document.getElementById("sessionVal").textContent = sessionId;
  
  // Show skeletons during initial chat fetch
  document.getElementById("chatSkeleton").style.display = "flex";
  
  await fetchChatHistory();
  
  document.getElementById("chatSkeleton").style.display = "none";

  // Start polling synchronization loop every 5 seconds
  setInterval(pollCustomerChatStatus, 5000);
};

// UUID Helper fallback
function generateUUID() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
    let r = Math.random() * 16 | 0, v = c == 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

// Fetch chat transcript log
async function fetchChatHistory() {
  try {
    const res = await fetch(`/api/chat/history/${sessionId}`);
    if (!res.ok) return;

    const data = await res.json();
    updatePortalSidebar(data);

    const history = data.history || [];
    chatLength = history.length;

    const feed = document.getElementById("chatFeed");
    // Preserve welcome message
    const welcomeHTML = feed.firstElementChild ? feed.firstElementChild.outerHTML : "";
    feed.innerHTML = welcomeHTML;

    // Render message bubbles
    history.forEach(msg => {
      appendChatBubble(msg.role, msg.content, msg.timestamp || new Date());
    });

    scrollChatFeed();
  } catch (err) {
    console.error("Failed to load chat history:", err);
  }
}

// Draw a single message bubble with avatar representation
function appendChatBubble(role, content, timeVal) {
  const feed = document.getElementById("chatFeed");
  const msgDiv = document.createElement("div");
  
  let cleanRole = role;
  if (role === "assistant") cleanRole = "assistant";
  if (role === "user") cleanRole = "user";
  if (role === "human_agent") cleanRole = "human_agent";

  msgDiv.className = `chat-msg ${cleanRole}`;

  // Avatar Icons
  let avatarHTML = '<i class="fa-solid fa-robot"></i>';
  if (cleanRole === "user") avatarHTML = '<i class="fa-solid fa-user"></i>';
  if (cleanRole === "human_agent") avatarHTML = '<i class="fa-solid fa-user-tie"></i>';

  msgDiv.innerHTML = `
    <div class="avatar">${avatarHTML}</div>
    <div class="msg-content-wrapper">
      <div class="chat-msg-bubble">${content}</div>
      <div class="chat-msg-time">${formatTimestamp(timeVal)}</div>
    </div>
  `;

  feed.appendChild(msgDiv);
}

// Send user text message
async function sendTextMessage() {
  const input = document.getElementById("chatInput");
  if (!input) return;

  const text = input.value.trim();
  if (!text) return;

  input.value = "";
  
  // Render user message bubble locally
  appendChatBubble("user", text, new Date());
  scrollChatFeed();

  // Show typing bouncing indicator
  const indicator = document.getElementById("typingIndicator");
  indicator.style.display = "flex";

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, text: text })
    });

    indicator.style.display = "none";

    if (!res.ok) {
      showToast("Chat request failed. Server error.", "error");
      return;
    }

    const data = await res.json();
    appendChatBubble("assistant", data.agent_response, new Date());
    
    // Play voice audio if response audio is available and voice mode was active
    if (data.audio_response_url && voiceMode) {
      playAudioResponse(data.audio_response_url);
    }

    updatePortalSidebar(data);
    scrollChatFeed();
  } catch (err) {
    indicator.style.display = "none";
    showToast("Connection to support service timed out.", "error");
  }
}

// Formats KeyPress Enter
function handleKeyPress(event) {
  if (event.key === "Enter") {
    sendTextMessage();
  }
}

// Toggle Voice Record status
function toggleSpeechRecording() {
  const recordBtn = document.getElementById("recordBtn");
  
  if (VoiceService.isRecording) {
    // Stop recording and process
    recordBtn.classList.remove("recording");
    VoiceService.stop();
  } else {
    // Start recording
    recordBtn.classList.add("recording");
    VoiceService.start(
      () => {
        // Started recording callback
      },
      async (blob) => {
        // Stopped recording callback (handles upload)
        await uploadSpeechBlob(blob);
      }
    );
  }
}

// Upload raw recording segment to speech parser
async function uploadSpeechBlob(audioBlob) {
  const overlay = document.getElementById("voiceLoadingOverlay");
  overlay.style.display = "flex";

  const formData = new FormData();
  formData.append("session_id", sessionId);
  formData.append("file", audioBlob, "speech.webm");

  try {
    const response = await fetch("/api/chat/voice", {
      method: "POST",
      body: formData
    });

    overlay.style.display = "none";

    if (!response.ok) {
      showToast("Audio transcription failed. Try speaking louder.", "error");
      return;
    }

    const data = await response.json();
    
    // Render text transcript bubble for user
    if (data.transcribed_text) {
      appendChatBubble("user", data.transcribed_text, new Date());
    }
    
    // Render AI answer
    appendChatBubble("assistant", data.agent_response, new Date());
    
    // Enable voice mode
    voiceMode = true;
    document.getElementById("voiceModeVal").textContent = "ON";
    document.getElementById("voiceModeVal").className = "badge badge-status-resolved";
    showToast("Voice Mode Activated.", "success");

    // Play response out loud
    if (data.audio_response_url) {
      playAudioResponse(data.audio_response_url);
    }

    updatePortalSidebar(data);
    scrollChatFeed();
  } catch (err) {
    overlay.style.display = "none";
    console.error(err);
    showToast("Voice upload failed.", "error");
  }
}

// HTML5 Speech audio readback
function playAudioResponse(url) {
  const player = document.getElementById("audioPlayer");
  if (!player) return;
  player.src = url;
  player.play().catch(e => {
    console.warn("Autoplay block: Interaction required before audio playback.", e);
  });
}

// Auto poll status and new message updates
async function pollCustomerChatStatus() {
  try {
    const res = await fetch(`/api/chat/history/${sessionId}`);
    if (!res.ok) return;

    const data = await res.json();
    updatePortalSidebar(data);

    const history = data.history || [];
    
    // If length changes (e.g. human replies appended), redraw feed
    if (history.length > chatLength) {
      chatLength = history.length;
      const feed = document.getElementById("chatFeed");
      const welcomeHTML = feed.firstElementChild ? feed.firstElementChild.outerHTML : "";
      feed.innerHTML = welcomeHTML;

      history.forEach(msg => {
        appendChatBubble(msg.role, msg.content, msg.timestamp || new Date());
      });
      scrollChatFeed();
      showToast("Support chat updated.", "info");
    }

    // Capture Resolved status to trigger feedback survey modal
    if (data.status === "Resolved" && currentStatus !== "Resolved") {
      currentStatus = "Resolved";
      document.getElementById("feedbackOverlay").style.display = "flex";
      showToast("Conversation resolved. Review survey opened.", "success");
    }
  } catch (err) {
    console.warn("Poll update failed.");
  }
}

// Sync metadata sidebar values
function updatePortalSidebar(data) {
  if (!data) return;

  // Active Issue
  document.getElementById("currentIssueVal").textContent = data.current_issue || "General Help";

  // Assignee
  document.getElementById("activeAgentVal").textContent = data.ticket_id ? "Human Support Team" : "AI Virtual Assistant";

  // Status
  const statusEl = document.getElementById("workflowStatus");
  statusEl.textContent = data.status || "Active";
  statusEl.className = "badge"; // reset
  if (data.status === "Active") statusEl.classList.add("badge-status-active");
  if (data.status === "Waiting for User") statusEl.classList.add("badge-status-waiting");
  if (data.status === "Escalated") statusEl.classList.add("badge-status-pending");
  if (data.status === "Resolved") statusEl.classList.add("badge-status-resolved");
  if (data.status === "Closed") statusEl.classList.add("badge-status-closed");

  // Escalated Ticket fields
  if (data.ticket_id) {
    ticketId = data.ticket_id;
    document.getElementById("ticketIdRow").style.display = "flex";
    document.getElementById("ticketIdVal").textContent = data.ticket_id;
    
    // Priority
    document.getElementById("priorityRow").style.display = "flex";
    const prioEl = document.getElementById("priorityVal");
    prioEl.textContent = data.priority || "Low";
    prioEl.className = "badge";
    prioEl.classList.add(`badge-prio-${(data.priority || "Low").toLowerCase()}`);

    // Sentiment
    document.getElementById("sentimentRow").style.display = "flex";
    document.getElementById("sentimentVal").textContent = data.sentiment || "Neutral";
  } else {
    document.getElementById("ticketIdRow").style.display = "none";
    document.getElementById("priorityRow").style.display = "none";
    document.getElementById("sentimentRow").style.display = "none";
  }

  // Last Sync
  document.getElementById("lastUpdatedVal").textContent = new Date().toLocaleTimeString();
}

// Star rating clicks selector
function rateStars(stars) {
  selectedStars = stars;
  const spans = document.querySelectorAll(".feedback-star");
  spans.forEach((span, idx) => {
    if (idx < stars) {
      span.classList.add("active");
    } else {
      span.classList.remove("active");
    }
  });
}

// Flag issue resolved status
function setIssueResolved(flag) {
  isResolvedFlag = flag;
  const yBtn = document.getElementById("resolvedYes");
  const nBtn = document.getElementById("resolvedNo");

  if (flag) {
    yBtn.className = "btn btn-primary";
    nBtn.className = "btn btn-secondary";
  } else {
    yBtn.className = "btn btn-secondary";
    nBtn.className = "btn btn-primary";
  }
}

// Submit survey metrics POST
async function submitCustomerFeedback() {
  if (!ticketId) {
    showToast("Feedback submission failed: No ticket ID associated.", "error");
    return;
  }

  const comments = document.getElementById("feedbackComments").value;
  
  try {
    const res = await fetch(`/api/tickets/${ticketId}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        resolved: isResolvedFlag,
        rating: selectedStars,
        comments: comments
      })
    });

    if (res.ok) {
      document.getElementById("feedbackOverlay").style.display = "none";
      showToast("Thank you! Feedback logged successfully.", "success");
      await fetchChatHistory();
    } else {
      showToast("Failed to submit feedback.", "error");
    }
  } catch (err) {
    showToast("Error connecting to feedback service.", "error");
  }
}

// Clear localStorage session identifier
function confirmResetSession() {
  showConfirm(
    "Reset Conversation?",
    "Are you sure you want to clear your current support history and start a new session?",
    () => {
      localStorage.removeItem("custSessionId");
      showToast("Session cleared. Loading new workspace...", "success");
      setTimeout(() => {
        window.location.reload();
      }, 1000);
    }
  );
}

// Copy session details
function copyId(elementId, label) {
  const val = document.getElementById(elementId).textContent;
  copyToClipboard(val, label);
}

// Auto scroll timeline container
function scrollChatFeed() {
  const feed = document.getElementById("chatFeed");
  feed.scrollTop = feed.scrollHeight;
}
