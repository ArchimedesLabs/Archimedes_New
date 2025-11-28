/* app.js — Streaming, History, Persistence, Highlighting, File Artifacts, Settings & Theme */

const apiBase = ""; 

// DOM Elements
const messagesEl = document.getElementById("messages");
const promptForm = document.getElementById("promptForm");
const promptInput = document.getElementById("promptInput");
const newBtn = document.getElementById("newBtn");
const designAiBtn = document.getElementById("designAiBtn"); 
const historyListEl = document.getElementById("historyList");

// New Design & Project Elements
const projectListEl = document.getElementById("projectList");
const sidebarLabel = document.getElementById("sidebarLabel");
const chatArea = document.getElementById("chatArea");
const designArea = document.getElementById("designArea");
const composerArea = document.getElementById("composerArea");
const designGreeting = document.getElementById("designGreeting");

// --- NEW: Design Page Specific Elements (design.html) ---
const designPromptForm = document.getElementById("designPromptForm");
const designPromptInput = document.getElementById("designPromptInput");
const designMessagesEl = document.getElementById("designMessages");
const designSendBtn = document.getElementById("designSendBtn");

// New Top Right Profile Elements
const userTopProfile = document.getElementById("user-top-profile");
const userAvatar = document.getElementById("user-avatar");
const topDisplayName = document.getElementById("top-display-name");
const topDisplayPlan = document.getElementById("top-display-plan");
const topDisplayExpiry = document.getElementById("top-display-expiry");

const openAuthBtn = document.getElementById("openAuthBtn");
const sendBtn = document.getElementById("sendBtn");

// Model Menu Elements
const modelMenu = document.getElementById("modelMenu");
const modelSelectorBtn = document.getElementById("modelSelectorBtn");
const modelBtnText = document.getElementById("modelBtnText");

// Modal Elements
const fileModal = document.getElementById("fileModal");
const fileModalTitle = document.getElementById("fileModalTitle");
const fileModalCode = document.getElementById("fileModalCode");
const closeFileModalBtn = document.getElementById("closeFileModalBtn");
const closeFileModalOverlay = document.getElementById("closeFileModalOverlay");

// NEW UPGRADE MODAL ELEMENTS
const upgradeModal = document.getElementById("upgradeModal");
const closeUpgradeModalBtn = document.getElementById("closeUpgradeModalBtn");
const closeUpgradeModalOverlay = document.getElementById("closeUpgradeModalOverlay");
const modalSignInBtn = document.getElementById("modalSignInBtn");
const modalUpgradeBtn = document.getElementById("modalUpgradeBtn");
const upgradeModalText = document.getElementById("upgradeModalText");

// CLAIM MODAL ELEMENTS
const claimModal = document.getElementById("claimModal");
const claimBtn = document.getElementById("claimBtn");

// Settings & Delete Elements
const settingsBtn = document.getElementById("settingsBtn");
const settingsMenu = document.getElementById("settingsMenu");
const toggleThemeBtn = document.getElementById("toggleThemeBtn");
const deleteHistoryBtn = document.getElementById("deleteHistoryBtn");
const deleteModal = document.getElementById("deleteModal");
const cancelDeleteBtn = document.getElementById("cancelDeleteBtn");
const confirmDeleteBtn = document.getElementById("confirmDeleteBtn");
const closeDeleteModalBtn = document.getElementById("closeDeleteModalBtn");
const closeDeleteModalOverlay = document.getElementById("closeDeleteModalOverlay");

// NEW: Upload Elements
const fileInput = document.getElementById("fileInput");
const uploadBtn = document.getElementById("uploadBtn");
const attachmentArea = document.getElementById("attachmentArea");

// State
let currentChatId = null;
let chatHistory = [];
let isLoggedIn = false; 
let isGenerating = false;
let abortController = null;
let currentMode = 'efficient'; 
let isPlusUser = false; 
let attachedFiles = []; 

// SVG Icons
const ICON_SEND = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>`;
const ICON_STOP = `<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="6" y="6" width="12" height="12" rx="2"></rect></svg>`;
const ICON_FILE = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>`;
const ICON_CLOSE = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`;

document.addEventListener("DOMContentLoaded", async () => {
    loadTheme(); 
    await checkLoginStatus();
    currentChatId = generateUUID();
    
    if (historyListEl) loadSidebar();
    
    if (promptInput) promptInput.focus();
    if (designPromptInput) designPromptInput.focus();
});

// --- 0. Model Menu Logic ---
function toggleModelMenu() {
    if(modelMenu) modelMenu.classList.toggle("show");
}

function selectModel(mode) {
    if (isGenerating) return; 
    currentMode = mode;
    
    document.querySelectorAll('.model-option').forEach(el => el.classList.remove('selected'));
    
    if (mode === 'speed') {
        const speedOpt = document.getElementById('option-speed');
        if(speedOpt) speedOpt.classList.add('selected');
        if(modelBtnText) modelBtnText.textContent = "Fast";
    } else {
        const effOpt = document.getElementById('option-efficient');
        if(effOpt) effOpt.classList.add('selected');
        if(modelBtnText) modelBtnText.textContent = "Efficient";
    }
    
    if(modelMenu) modelMenu.classList.remove("show");
}
window.toggleModelMenu = toggleModelMenu;
window.selectModel = selectModel;

// CLICK LISTENER FOR PROFILE & MENUS
if (userTopProfile) {
    userTopProfile.addEventListener("click", (e) => {
        e.stopPropagation();
        const dropdown = userTopProfile.querySelector('.user-dropdown');
        if (dropdown) dropdown.classList.toggle('show');
    });
}

document.addEventListener("click", (e) => {
    if (settingsMenu && settingsMenu.classList.contains("show") && !settingsMenu.contains(e.target) && e.target !== settingsBtn) {
        settingsMenu.classList.remove("show");
    }
    if (modelMenu && modelMenu.classList.contains("show") && !modelMenu.contains(e.target) && (!modelSelectorBtn || !modelSelectorBtn.contains(e.target))) {
        modelMenu.classList.remove("show");
    }
    const userDropdown = userTopProfile ? userTopProfile.querySelector('.user-dropdown') : null;
    if (userDropdown && userDropdown.classList.contains("show") && !userTopProfile.contains(e.target)) {
        userDropdown.classList.remove("show");
    }
});

// --- 1. Theme Logic ---
function loadTheme() {
    const theme = localStorage.getItem("archimedes_theme");
    if (theme === "light") {
        document.body.classList.add("light-theme");
    }
}

function toggleTheme() {
    document.body.classList.toggle("light-theme");
    localStorage.setItem("archimedes_theme", document.body.classList.contains("light-theme") ? "light" : "dark");
}

// --- 2. Settings Menu Logic ---
if (settingsBtn) {
    settingsBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        settingsMenu.classList.toggle("show");
    });
}
if (toggleThemeBtn) {
    toggleThemeBtn.addEventListener("click", () => {
        toggleTheme();
    });
}

// --- 3. Delete History Logic ---
if (deleteHistoryBtn) {
    deleteHistoryBtn.addEventListener("click", () => {
        settingsMenu.classList.remove("show");
        deleteModal.classList.add("active");
    });
}
function closeDeleteModal() {
    if(deleteModal) deleteModal.classList.remove("active");
}
if (cancelDeleteBtn) cancelDeleteBtn.addEventListener("click", closeDeleteModal);
if (closeDeleteModalBtn) closeDeleteModalBtn.addEventListener("click", closeDeleteModal);
if (closeDeleteModalOverlay) closeDeleteModalOverlay.addEventListener("click", closeDeleteModal);

if (confirmDeleteBtn) {
    confirmDeleteBtn.addEventListener("click", async () => {
        try {
            if (isLoggedIn) await fetch('/api/delete_history', { method: 'POST' });
            localStorage.removeItem("archimedes_chats");
            
            if(historyListEl) historyListEl.innerHTML = "";
            if(messagesEl) messagesEl.innerHTML = "";
            showEmptyState(true);
            chatHistory = [];
            currentChatId = generateUUID();
            
            closeDeleteModal();
        } catch (e) {
            console.error("Delete failed", e);
            alert("Failed to delete history.");
        }
    });
}

// --- 4. Auth & Storage Logic ---
function triggerAuthPopup() {
    const width = 400, height = 500;
    const left = (window.innerWidth - width) / 2;
    const top = (window.innerHeight - height) / 2;
    const popup = window.open('/auth_popup', 'ArchimedesAuth', `width=${width},height=${height},top=${top},left=${left},menubar=no,toolbar=no,status=no`);
    const timer = setInterval(async () => {
        if (popup.closed) {
            clearInterval(timer);
            await checkLoginStatus();
            if (isLoggedIn) {
                window.location.reload();
            }
        }
    }, 1000);
}

if (openAuthBtn) {
    openAuthBtn.addEventListener("click", triggerAuthPopup);
}

// --- 5. Upgrade/Design Button Logic ---

async function checkLoginStatus() {
    console.log("Checking login status...");
    try {
        const res = await fetch('/api/health?t=' + Date.now());
        if(res.ok) {
            const data = await res.json();
            if(data.user) {
                console.log("User logged in:", data.user);
                isLoggedIn = true;
                
                if(openAuthBtn) openAuthBtn.style.display = 'none';
                
                if(userTopProfile) {
                    userTopProfile.style.display = 'flex'; 
                    
                    const name = data.user.name || data.user.email || "User";
                    if(topDisplayName) topDisplayName.textContent = name;
                    
                    if(userAvatar) {
                        userAvatar.src = data.user.picture || "https://ui-avatars.com/api/?name=" + encodeURIComponent(name) + "&background=random";
                    }

                    if (data.is_plus || data.user.isArchimedesPlus) {
                        isPlusUser = true; 
                        updateBranding(); 
                        
                        if(topDisplayPlan) {
                            topDisplayPlan.textContent = "Archimedes Plus";
                            topDisplayPlan.style.color = "#4D6BFE";
                        }
                        
                        if(topDisplayExpiry && data.expiry) {
                            try {
                                const dateObj = new Date(data.expiry);
                                const dateStr = dateObj.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
                                topDisplayExpiry.textContent = "Valid until " + dateStr;
                                topDisplayExpiry.style.display = 'block';
                            } catch(e) {
                                topDisplayExpiry.style.display = 'none';
                            }
                        }
                    } else {
                        if(topDisplayPlan) {
                            topDisplayPlan.textContent = "Basic Plan";
                            topDisplayPlan.style.color = "#8e8ea0";
                        }
                        if(topDisplayExpiry) topDisplayExpiry.style.display = 'none';
                    }
                }
                
                if (data.is_plus || data.user.isArchimedesPlus) {
                    unlockDesignButton();
                }

                if (data.needs_claim) {
                    showClaimModal();
                }
            } else {
                console.log("User not logged in.");
                if(openAuthBtn) openAuthBtn.style.display = 'flex';
                if(userTopProfile) userTopProfile.style.display = 'none';
            }
        }
    } catch(e) {
        console.log("Health check failed, assuming guest", e);
    }
}

function updateBranding() {
    if (isPlusUser) {
        const brandLogo = document.querySelector('.brand-logo');
        if (brandLogo) brandLogo.src = "logo-plus.png";

        const emptyLogo = document.querySelector('.empty-logo');
        if (emptyLogo) emptyLogo.src = "logo-plus.png";

        const favicon = document.querySelector("link[rel*='icon']");
        if (favicon) favicon.href = "logo-plus.png";
    }
}

function unlockDesignButton() {
    if (designAiBtn) {
        designAiBtn.classList.remove("locked");
        designAiBtn.classList.add("premium-unlocked");
        designAiBtn.title = "Design a new AI model";
    }
}

// === CLAIM LOGIC ===
function showClaimModal() {
    if (claimModal) {
        setTimeout(() => {
            claimModal.classList.add("active");
        }, 1000);
    }
}

if (claimBtn) {
    claimBtn.addEventListener("click", async () => {
        try {
            claimBtn.textContent = "Activating...";
            claimBtn.disabled = true;
            
            const res = await fetch('/api/claim_plus', { method: 'POST' });
            const data = await res.json();
            
            if (data.success) {
                claimModal.classList.remove("active");
                isPlusUser = true; 
                updateBranding();  
                unlockDesignButton();
                
                if(topDisplayPlan) {
                    topDisplayPlan.textContent = "Archimedes Plus";
                    topDisplayPlan.style.color = "#4D6BFE";
                }
                
                if(topDisplayExpiry && data.expiry) {
                    const dateObj = new Date(data.expiry);
                    const dateStr = dateObj.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
                    topDisplayExpiry.textContent = "Valid until " + dateStr;
                    topDisplayExpiry.style.display = 'block';
                }

                alert("Archimedes Plus Activated! Your membership is valid until " + data.expiry.split('T')[0]);
            } else {
                alert("Could not activate membership. Please try again.");
                claimBtn.disabled = false;
                claimBtn.textContent = "Claim 1 Year Free";
            }
        } catch (e) {
            console.error(e);
            alert("Error connecting to server.");
            claimBtn.disabled = false;
            claimBtn.textContent = "Claim 1 Year Free";
        }
    });
}


if (designAiBtn) {
    designAiBtn.addEventListener("click", () => {
        if (designAiBtn.classList.contains("locked")) {
            if (isLoggedIn) {
                upgradeModalText.textContent = "Upgrade to Archimedes Plus to unlock AI Design capabilities.";
                modalSignInBtn.style.display = "none";
                modalUpgradeBtn.style.display = "flex";
            } else {
                upgradeModalText.textContent = "Sign in to subscribe to Archimedes Plus and design your own AI models.";
                modalSignInBtn.style.display = "flex";
                modalUpgradeBtn.style.display = "none";
            }
            upgradeModal.classList.add("active");
        } else {
            window.location.href = "/design";
        }
    });
}

// Modal Actions
if (modalSignInBtn) {
    modalSignInBtn.addEventListener("click", () => {
        upgradeModal.classList.remove("active");
        triggerAuthPopup();
    });
}

if (modalUpgradeBtn) {
    modalUpgradeBtn.addEventListener("click", () => {
        alert("Redirecting to payment gateway... (Mock)");
    });
}

if (closeUpgradeModalBtn) {
    closeUpgradeModalBtn.addEventListener("click", () => upgradeModal.classList.remove("active"));
}
if (closeUpgradeModalOverlay) {
    closeUpgradeModalOverlay.addEventListener("click", () => upgradeModal.classList.remove("active"));
}

// === NEW: UPLOAD HANDLING LOGIC (Support Images) ===
if (uploadBtn && fileInput) {
    uploadBtn.addEventListener("click", () => {
        fileInput.click();
    });
    
    fileInput.addEventListener("change", (e) => {
        const files = Array.from(e.target.files);
        if (files.length === 0) return;

        files.forEach(file => {
            if (attachedFiles.some(f => f.name === file.name)) return;
            
            const reader = new FileReader();
            
            // CHECK IF IMAGE
            if (file.type.startsWith('image/')) {
                // make onload async so we can call OCR immediately
                reader.onload = async (ev) => {
                    const dataUrl = ev.target.result;
                    attachedFiles.push({
                        name: file.name,
                        type: 'image',
                        content: dataUrl // Base64 Data URL
                    });
                    renderAttachments();

                    // AUTOMATIC: Process uploaded image immediately with OCR and show result
                    try {
                        const ocrResults = await processImagesForOCR([{ name: file.name, type: 'image', content: dataUrl }]);
                        if (ocrResults && ocrResults.length > 0) {
                            const res = ocrResults[0];
                            const safeName = res.name || file.name;
                            const text = res.text || "";

                            // Append OCR result as a bot/system message so user gets immediate feedback
                            if (messagesEl) {
                                const botDiv = appendMessage("", "bot");
                                if (text.trim()) {
                                    botDiv.appendChild(renderMessageContent(`[OCR ${safeName}]:\n` + text));
                                } else {
                                    botDiv.appendChild(renderMessageContent(`[OCR ${safeName}]: No text extracted`));
                                }
                                messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
                                chatHistory.push({ role: "bot", content: `[OCR ${safeName}]\n` + text });
                                saveCurrentChat(null);
                            }
                        }
                    } catch (err) {
                        console.error("Auto OCR failed:", err);
                    }
                };
                reader.readAsDataURL(file); // Important for images
            } else {
                // TEXT/CODE FILES
                reader.onload = (ev) => {
                    attachedFiles.push({
                        name: file.name,
                        type: 'text',
                        content: ev.target.result // Text Content
                    });
                    renderAttachments();
                };
                reader.readAsText(file);
            }
        });
        
        fileInput.value = ""; 
    });
}

function renderAttachments() {
    if (!attachmentArea) return;
    
    attachmentArea.innerHTML = "";
    if (attachedFiles.length > 0) {
        attachmentArea.classList.add("show");
        attachedFiles.forEach((file, index) => {
            const chip = document.createElement("div");
            chip.className = "attachment-chip";
            
            const icon = document.createElement("span");
            icon.innerHTML = ICON_FILE;
            icon.style.display = "flex";
            
            const name = document.createElement("span");
            name.textContent = file.name;
            
            const remove = document.createElement("span");
            remove.className = "attachment-remove";
            remove.innerHTML = ICON_CLOSE;
            remove.onclick = () => {
                attachedFiles.splice(index, 1);
                renderAttachments();
            };
            
            chip.appendChild(icon);
            chip.appendChild(name);
            chip.appendChild(remove);
            attachmentArea.appendChild(chip);
        });
    } else {
        attachmentArea.classList.remove("show");
    }
}

// --------- IMAGE OCR helper (calls backend /api/vision) -----------
async function processImagesForOCR(images) {
    // images: array of { name, type, content } where content for images is dataURL
    if (!images || images.length === 0) return [];

    const payloadImages = images
        .filter(f => f.type === 'image')
        .map(f => ({ name: f.name, content: f.content }));

    if (payloadImages.length === 0) return [];

    try {
        const res = await fetch(apiBase + "/api/vision", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ images: payloadImages })
        });
        if (!res.ok) {
            console.warn("Vision OCR failed:", await res.text());
            return [];
        }
        const data = await res.json();
        if (data && data.success && Array.isArray(data.results)) {
            return data.results; // [{name, text}, ...]
        }
        return [];
    } catch (err) {
        console.error("processImagesForOCR error:", err);
        return [];
    }
}

async function loadSidebar() {
    if(!historyListEl) return;
    
    historyListEl.innerHTML = "";
    let savedChats = [];

    if (isLoggedIn) {
        try {
            const res = await fetch('/api/history');
            if(res.ok) savedChats = await res.json();
        } catch(e) { console.error("Fetch history error", e); }
    } else {
        const raw = localStorage.getItem("archimedes_chats");
        if(raw) savedChats = JSON.parse(raw);
    }

    savedChats.forEach(chat => {
        const div = document.createElement("div");
        div.className = "history-item";
        if(chat.chatId === currentChatId) div.classList.add("active");
        div.textContent = chat.title || "Untitled Conversation";
        div.onclick = () => loadConversation(chat.chatId);
        historyListEl.appendChild(div);
    });
}

async function saveCurrentChat(newTitle = null) {
    if(!currentChatId) return;

    const chatData = {
        chatId: currentChatId,
        title: newTitle || "New Chat", 
        history: chatHistory,
        updated_at: new Date().toISOString()
    };

    if (isLoggedIn) {
        await fetch('/api/save_chat', {
            method: 'POST',
            body: JSON.stringify(chatData)
        });
    } else {
        let chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        const index = chats.findIndex(c => c.chatId === currentChatId);
        if(index > -1) {
            if(newTitle) chats[index].title = newTitle;
            chats[index].history = chatHistory;
            chats[index].updated_at = chatData.updated_at;
        } else {
            chats.unshift(chatData);
        }
        localStorage.setItem("archimedes_chats", JSON.stringify(chats));
    }
    loadSidebar();
}

async function loadConversation(chatId) {
    if (isGenerating) return; 
    if(chatId === currentChatId) return;

    if(messagesEl) messagesEl.innerHTML = "";
    currentChatId = chatId;
    chatHistory = [];
    attachedFiles = []; 
    renderAttachments();
    
    let data = null;

    if(isLoggedIn) {
        const res = await fetch(`/api/history/${chatId}`);
        if(res.ok) data = await res.json();
    } else {
        const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        data = chats.find(c => c.chatId === chatId);
    }

    if(data) {
        chatHistory = data.history;
        showEmptyState(false);
        chatHistory.forEach(msg => {
            appendMessage(msg.content, msg.role);
        });
    }
    loadSidebar();
}

if(newBtn) {
    newBtn.addEventListener("click", () => { 
        exitDesignMode(); 

        if (isGenerating) return;
        if(messagesEl) messagesEl.innerHTML = ""; 
        showEmptyState(true); 
        if(promptInput) promptInput.value = ""; 
        chatHistory = []; 
        attachedFiles = []; 
        renderAttachments();
        currentChatId = generateUUID(); 
        if(promptInput) promptInput.focus();
        loadSidebar();
    });
}

if (sendBtn) {
    sendBtn.addEventListener("click", (e) => {
        if (isGenerating) {
            e.preventDefault();
            e.stopPropagation();
            stopGeneration();
        }
    });
}

if (promptForm) {
    promptForm.addEventListener("submit", onSubmit);
}

function updateButtonState(state) {
    if (!sendBtn) return;
    
    if (state === 'loading') {
        isGenerating = true;
        sendBtn.innerHTML = ICON_STOP;
    } else {
        isGenerating = false;
        sendBtn.innerHTML = ICON_SEND;
    }
}

function stopGeneration() {
    if (abortController) {
        abortController.abort();
        abortController = null;
        updateButtonState('idle');
        
        if(designSendBtn) {
            isGenerating = false;
            designSendBtn.innerHTML = ICON_SEND;
        }
    }
}

async function onSubmit(e){
  e.preventDefault();
  if (isGenerating) return;

  let promptText = promptInput.value.trim();
  
  // PACKAGE FILES FOR BACKEND (HANDLE IMAGES VS TEXT)
  let fileData = [];
  if (attachedFiles.length > 0) {
      attachedFiles.forEach(f => {
          if (f.type === 'image') {
              // FIXED: Do NOT send the raw image base64 to the Chat LLM.
              // Just send a placeholder saying an image was attached.
              // The OCR content will be appended below in the 'OCR' block.
              fileData.push(`\n\n[Attached Image: ${f.name}] (Content processed via OCR below)`);
          } else {
              // For text files, we still send content as usual
              fileData.push(`\n\nFile: ${f.name}\n\`\`\`\n${f.content}\n\`\`\`\n`);
          }
      });

      // If there are attached images, call the backend OCR endpoint first
      const imageFiles = attachedFiles.filter(f => f.type === 'image');
      if (imageFiles.length > 0) {
          // show a temporary status to the user
          const ocrStatus = document.createElement("div");
          ocrStatus.className = "ocr-status";
          ocrStatus.textContent = "Extracting text from attached images...";
          if (messagesEl) messagesEl.appendChild(ocrStatus);
          try {
              const ocrResults = await processImagesForOCR(imageFiles);
              // append OCR results to fileData as text blocks
              ocrResults.forEach(r => {
                  const safeName = r.name || 'image';
                  const text = r.text || "";
                  if (text.trim()) {
                      fileData.push(`\n\n[IMAGE_OCR: ${safeName}]\n${text}\n[END_IMAGE_OCR]\n`);
                  } else {
                      fileData.push(`\n\n[IMAGE_OCR: ${safeName}]\n<No text extracted>\n[END_IMAGE_OCR]\n`);
                  }
              });
          } catch (e) {
              console.error("OCR processing failed", e);
              // continue without OCR results
          } finally {
              if (ocrStatus && ocrStatus.parentNode) ocrStatus.parentNode.removeChild(ocrStatus);
          }
      }
      
      if (promptText) {
          promptText += fileData.join("\n");
      } else {
          promptText = "Analyze the attached files." + fileData.join("\n");
      }
  }

  if(!promptText) return;

  updateButtonState('loading');
  abortController = new AbortController();

  let uiPrompt = promptInput.value.trim();
  if (attachedFiles.length > 0) {
      if (!uiPrompt) uiPrompt = "Analyze the attached files.";
      uiPrompt += ` <br><span style="font-size:11px; opacity:0.7;">[Attached: ${attachedFiles.map(f=>f.name).join(', ')}]</span>`;
  }

  appendMessage(uiPrompt, "user");
  chatHistory.push({ role: "user", content: promptText });
  
  promptInput.value = "";
  attachedFiles = [];
  renderAttachments();
  
  showEmptyState(false); 

  const botMsgDiv = appendMessage("", "bot");
  const statusSpan = document.createElement("span");
  statusSpan.className = "thinking-status";
  statusSpan.style.color = "#4D6BFE"; 
  statusSpan.textContent = currentMode === 'speed' ? "Archimedes is working..." : "Archimedes is thinking...";
  botMsgDiv.appendChild(statusSpan);

  try {
    const historyPayload = chatHistory.slice(0, -1).slice(-8);

    const response = await fetch(apiBase + "/api/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ 
          prompt: promptText, 
          history: historyPayload,
          mode: currentMode 
      }),
      signal: abortController.signal
    });

    if(!response.ok) throw new Error("Server error");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalFullText = "";
    let isFirstChunk = true;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop(); 

      for (const line of lines) {
        if (!line.trim()) continue;
        try {
          const data = JSON.parse(line);

          if (data.status) {
            statusSpan.textContent = "… " + data.status;
          } 
          else if (data.chunk) {
            if (isFirstChunk) {
              botMsgDiv.innerHTML = ""; 
              isFirstChunk = false;
            }
            finalFullText += data.chunk;
            const frag = renderMessageContent(finalFullText);
            botMsgDiv.innerHTML = ""; 
            botMsgDiv.appendChild(frag);
            messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
          }
          else if (data.title) {
              saveCurrentChat(data.title);
          }
          else if (data.error) {
             botMsgDiv.innerHTML += `<br><span style="color:#ff4d4d">Error: ${data.error}</span>`;
          }
        } catch (err) { console.error("Stream parse error", err); }
      }
    }

    chatHistory.push({ role: "bot", content: finalFullText });
    saveCurrentChat(null);

  } catch(err){
    if (err.name === 'AbortError') {
        botMsgDiv.innerHTML += "<br><span style='color:#8e8ea0; font-size:12px;'>[Stopped]</span>";
        chatHistory.push({ role: "bot", content: botMsgDiv.textContent.replace("[Stopped]", "") });
        saveCurrentChat(null);
    } else {
        botMsgDiv.innerHTML = `<span style="color:#ff4d4d">Network error: ${err.message}</span>`;
    }
  } finally {
      updateButtonState('idle');
      abortController = null;
  }
}

// --- Utils ---

function generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        var r = Math.random() * 16 | 0, v = c == 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

function showEmptyState(show = true){
  if (!messagesEl) return;
  if(show){
    const logoSrc = isPlusUser ? "logo-plus.png" : "logo.png";
    messagesEl.classList.add("empty");
    messagesEl.innerHTML = `
      <div class="empty-state">
        <div class="logo-glow-container"><img src="${logoSrc}" alt="" class="empty-logo" /></div>
        <h2>How can I assist you today?</h2>
      </div>`;
  } else {
    messagesEl.classList.remove("empty");
  }
}

function formatText(text) {
    let formatted = text
        .replace(/\*\*(.*?)\*\*/g, '<b>$1</b>') 
        .replace(/\*(.*?)\*/g, '<i>$1</i>')     
        .replace(/\n/g, '<br>');                 
    return formatted;
}

function renderMessageContent(text) {
  const frag = document.createDocumentFragment();
  const completeBlockRegex = /```([^\n]*)\n?([\s\S]*?)```/g;
  
  let lastIndex = 0;
  let match;

  while ((match = completeBlockRegex.exec(text)) !== null) {
    const before = text.slice(lastIndex, match.index);
    if (before) {
        const div = document.createElement("div");
        div.innerHTML = formatText(before);
        frag.appendChild(div);
    }

    const infoString = match[1] ? match[1].trim() : '';
    const codeText = match[2].replace(/\n$/, ""); 

    if (infoString.includes('.') || infoString.toLowerCase() === 'instructions.txt') {
        frag.appendChild(createFileArtifactElement(infoString, codeText));
    } else {
        frag.appendChild(createCodeBlockElement(infoString, codeText));
    }
    
    lastIndex = completeBlockRegex.lastIndex;
  }

  const remainder = text.slice(lastIndex);
  if (remainder) {
      const openBlockMatch = remainder.match(/```([^\n]*)\n?([\s\S]*)/);
      if (openBlockMatch) {
          const beforeOpen = remainder.slice(0, openBlockMatch.index);
          if (beforeOpen) {
            const div = document.createElement("div");
            div.innerHTML = formatText(beforeOpen); 
            frag.appendChild(div);
          }

          const infoString = openBlockMatch[1] ? openBlockMatch[1].trim() : '';
          const codeText = openBlockMatch[2]; 
          
          if (infoString.includes('.') || infoString.toLowerCase() === 'instructions.txt') {
              frag.appendChild(createFileArtifactElement(infoString, codeText));
          } else {
              frag.appendChild(createCodeBlockElement(infoString, codeText));
          }
      } else {
          const div = document.createElement("div");
          div.innerHTML = formatText(remainder); 
          frag.appendChild(div);
      }
  }
  return frag;
}

function createFileArtifactElement(filename, content) {
    const container = document.createElement("div");
    container.className = "file-artifact";
    
    const info = document.createElement("div");
    info.className = "file-info";
    
    const iconSpan = document.createElement("span");
    iconSpan.className = "file-icon";
    iconSpan.innerHTML = ICON_FILE;
    
    const nameSpan = document.createElement("span");
    nameSpan.textContent = filename || "Untitled File";
    
    info.appendChild(iconSpan);
    info.appendChild(nameSpan);
    
    const btn = document.createElement("button");
    btn.className = "btn-file-open";
    btn.textContent = "Open";
    btn.onclick = () => openFileModal(filename, content);
    
    container.appendChild(info);
    container.appendChild(btn);
    
    return container;
}

function createCodeBlockElement(language, codeText) {
    const codeWrap = document.createElement("div");
    codeWrap.className = "code-block";

    const pre = document.createElement("pre");
    const codeEl = document.createElement("code");
    
    if (language) {
        const cleanLang = language.split(' ')[0];
        codeEl.className = `language-${cleanLang}`;
    } else {
        codeEl.className = 'hljs'; 
    }
    
    codeEl.textContent = codeText;
    pre.appendChild(codeEl);
    codeWrap.appendChild(pre);

    if (window.hljs) {
        window.hljs.highlightElement(codeEl);
    }
    
    const copyBtn = document.createElement("button");
    copyBtn.className = "code-copy-btn";
    copyBtn.title = "Copy";
    copyBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>`;

    copyBtn.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(codeText);
            copyBtn.style.borderColor = "#4D6BFE";
            copyBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#4D6BFE" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
            setTimeout(() => { 
                copyBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>`;
                copyBtn.style.borderColor = ""; 
            }, 2000);
        } catch (err) {}
    });

    codeWrap.appendChild(copyBtn);
    return codeWrap;
}

function appendMessage(text, role = "bot"){
  const targetEl = messagesEl || designMessagesEl;
  if (!targetEl) return null;

  if(targetEl.classList.contains("empty")){
    targetEl.innerHTML = "";
    targetEl.classList.remove("empty");
  }
  const div = document.createElement("div");
  div.className = `message ${role === "user" ? "user" : "bot"}`;
  if(!text) { targetEl.appendChild(div); return div; }
  
  if (role === 'bot') {
      div.innerHTML = ""; 
      div.appendChild(renderMessageContent(text));
  } else {
      div.innerHTML = text;
  }
  targetEl.appendChild(div);
  targetEl.scrollTo({ top: targetEl.scrollHeight, behavior: 'smooth' });
  return div;
}

// --- Modal Logic ---
function openFileModal(filename, content) {
    if(!fileModal) return;

    fileModalTitle.textContent = filename || "File Viewer";
    fileModalCode.textContent = content;
    
    fileModalCode.className = 'hljs'; 
    
    if (filename && filename.includes('.')) {
        const ext = filename.split('.').pop();
        const langMap = { 'py': 'python', 'js': 'javascript', 'ts': 'typescript', 'html': 'xml', 'css': 'css', 'txt': 'plaintext' };
        const lang = langMap[ext] || ext;
        fileModalCode.classList.add(`language-${lang}`);
    }

    if (window.hljs) {
        window.hljs.highlightElement(fileModalCode);
    }
    
    fileModal.classList.add("active");
}

if (closeFileModalBtn) {
    closeFileModalBtn.addEventListener("click", () => {
        fileModal.classList.remove("active");
    });
}
if (closeFileModalOverlay) {
    closeFileModalOverlay.addEventListener("click", () => {
        fileModal.classList.remove("active");
    });
}

// --- Design Mode Logic (Index Page Toggle) ---
async function enterDesignMode() {
    if(!chatArea || !designArea) return; 

    // 1. UI Toggle
    chatArea.style.display = 'none';
    if(composerArea) composerArea.style.display = 'none'; 
    designArea.style.display = 'flex'; 
    
    if(historyListEl) historyListEl.style.display = 'none';
    if(projectListEl) projectListEl.style.display = 'flex';
    
    if(sidebarLabel) sidebarLabel.textContent = "Previous Projects";
    
    // 2. Fetch Random Greeting
    try {
        const res = await fetch('/api/greetings');
        if (res.ok) {
            const data = await res.json();
            if (data.greeting && designGreeting) {
                designGreeting.textContent = data.greeting;
            }
        }
    } catch (e) {
        console.error("Could not load greetings", e);
    }
}

function exitDesignMode() {
    if(!chatArea || !designArea) return;

    // Return to Standard Chat
    designArea.style.display = 'none';
    chatArea.style.display = 'block';
    if(composerArea) composerArea.style.display = 'flex';
    
    if(projectListEl) projectListEl.style.display = 'none';
    if(historyListEl) historyListEl.style.display = 'flex'; 
    
    if(sidebarLabel) sidebarLabel.textContent = "Recent Chats";
}

/* =========================================
   NEW: DESIGN PAGE CHAT LOGIC (design.html)
   ========================================= */

if (designPromptForm) {
    designPromptForm.addEventListener("submit", onDesignSubmit);
}

async function onDesignSubmit(e) {
    e.preventDefault();
    if (isGenerating) return;
    
    const text = designPromptInput.value.trim();
    if (!text) return;

    // 1. UI Cleanup
    designPromptInput.value = "";
    if (designMessagesEl && designMessagesEl.classList.contains("empty")) {
        designMessagesEl.classList.remove("empty");
        designMessagesEl.innerHTML = "";
    }

    // 2. Append User Message
    const userDiv = document.createElement("div");
    userDiv.className = "message user";
    userDiv.textContent = text;
    designMessagesEl.appendChild(userDiv);
    designMessagesEl.scrollTo({ top: designMessagesEl.scrollHeight, behavior: 'smooth' });

    // 3. Append Bot "Thinking"
    const botDiv = document.createElement("div");
    botDiv.className = "message bot";
    const statusSpan = document.createElement("span");
    statusSpan.className = "thinking-status";
    statusSpan.style.color = "#4D6BFE";
    statusSpan.textContent = "Designing architecture...";
    botDiv.appendChild(statusSpan);
    designMessagesEl.appendChild(botDiv);

    // 4. Update Button State
    isGenerating = true;
    if (designSendBtn) designSendBtn.innerHTML = ICON_STOP;
    
    abortController = new AbortController();

    try {
        // Reuse the main /api/ask endpoint but contextually prepended
        const response = await fetch(apiBase + "/api/ask", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ 
                prompt: "DESIGN SPECIFICATION TASK: " + text, 
                history: [], 
                mode: 'efficient' 
            }),
            signal: abortController.signal
        });

        if(!response.ok) throw new Error("Server error");

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let finalFullText = "";
        let isFirstChunk = true;

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split("\n");
            buffer = lines.pop(); 

            for (const line of lines) {
                if (!line.trim()) continue;
                try {
                    const data = JSON.parse(line);
                    // Handle chunks
                    if (data.chunk) {
                        if (isFirstChunk) {
                            botDiv.innerHTML = ""; 
                            isFirstChunk = false;
                        }
                        finalFullText += data.chunk;
                        // Use renderMessageContent for formatting
                        const frag = renderMessageContent(finalFullText);
                        botDiv.innerHTML = ""; 
                        botDiv.appendChild(frag);
                        designMessagesEl.scrollTo({ top: designMessagesEl.scrollHeight, behavior: 'smooth' });
                    }
                } catch (err) { console.error(err); }
            }
        }
    } catch (err) {
        if (err.name !== 'AbortError') {
            botDiv.innerHTML += `<br><span style="color:#ff4d4d">Error: ${err.message}</span>`;
        }
    } finally {
        isGenerating = false;
        if (designSendBtn) designSendBtn.innerHTML = ICON_SEND;
        abortController = null;
    }
}
