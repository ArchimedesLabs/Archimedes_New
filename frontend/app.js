/* app.js — Streaming, History, Persistence, Highlighting, File Artifacts, Settings & Theme */

const apiBase = ""; 

// DOM Elements
const messagesEl = document.getElementById("messages");
const promptForm = document.getElementById("promptForm");
const promptInput = document.getElementById("promptInput");
const newBtn = document.getElementById("newBtn");
// ADD THIS LINE:
const newDesignBtn = document.getElementById("newDesignBtn");
const designAiBtn = document.getElementById("designAiBtn"); 
const historyListEl = document.getElementById("historyList");

// New Design & Project Elements
const projectListEl = document.getElementById("projectList");
// [FIX] Add reference to the specific list in design.html
const designHistoryListEl = document.getElementById("designHistoryList");

const sidebarLabel = document.getElementById("sidebarLabel");
const chatArea = document.getElementById("chatArea");
const designArea = document.getElementById("designArea");
const composerArea = document.getElementById("composerArea");
const designGreeting = document.getElementById("designGreeting");

// Design Page Specific Elements
const designPromptForm = document.getElementById("designPromptForm");
const designPromptInput = document.getElementById("designPromptInput");
const designMessagesEl = document.getElementById("designMessages");
const designSendBtn = document.getElementById("designSendBtn");

// Top Right Profile Elements
const userTopProfile = document.getElementById("user-top-profile");
const userAvatar = document.getElementById("user-avatar");
const topDisplayName = document.getElementById("top-display-name");
const topDisplayPlan = document.getElementById("top-display-plan");
const topDisplayExpiry = document.getElementById("top-display-expiry");

const openAuthBtn = document.getElementById("openAuthBtn");
const sendBtn = document.getElementById("sendBtn");

// Model Menu
const modelMenu = document.getElementById("modelMenu");
const modelSelectorBtn = document.getElementById("modelSelectorBtn");
const modelBtnText = document.getElementById("modelBtnText");

// Modals
const fileModal = document.getElementById("fileModal");
const fileModalTitle = document.getElementById("fileModalTitle");
const fileModalCode = document.getElementById("fileModalCode");
const closeFileModalBtn = document.getElementById("closeFileModalBtn");
const closeFileModalOverlay = document.getElementById("closeFileModalOverlay");

const upgradeModal = document.getElementById("upgradeModal");
const closeUpgradeModalBtn = document.getElementById("closeUpgradeModalBtn");
const closeUpgradeModalOverlay = document.getElementById("closeUpgradeModalOverlay");
const modalSignInBtn = document.getElementById("modalSignInBtn");
const modalUpgradeBtn = document.getElementById("modalUpgradeBtn");
const upgradeModalText = document.getElementById("upgradeModalText");

const claimModal = document.getElementById("claimModal");
const claimBtn = document.getElementById("claimBtn");

// Settings
const settingsBtn = document.getElementById("settingsBtn");
const settingsMenu = document.getElementById("settingsMenu");
const toggleThemeBtn = document.getElementById("toggleThemeBtn");
const deleteHistoryBtn = document.getElementById("deleteHistoryBtn");
const deleteModal = document.getElementById("deleteModal");
const cancelDeleteBtn = document.getElementById("cancelDeleteBtn");
const confirmDeleteBtn = document.getElementById("confirmDeleteBtn");
const closeDeleteModalBtn = document.getElementById("closeDeleteModalBtn");
const closeDeleteModalOverlay = document.getElementById("closeDeleteModalOverlay");

// Upload
const fileInput = document.getElementById("fileInput");
const uploadBtn = document.getElementById("uploadBtn");
const attachmentArea = document.getElementById("attachmentArea");

// Code Canvas Elements
const codeCanvasList = document.getElementById("codeCanvasList");
const collapseCodeCanvas = document.getElementById("collapseCodeCanvas");
const codeCanvas = document.getElementById("codeCanvas"); 
const openCodeCanvasBtn = document.getElementById("openCodeCanvasBtn");

// Sidebar Toggle Elements
const mainSidebar = document.getElementById("mainSidebar");
const closeSidebarBtn = document.getElementById("closeSidebarBtn");
const showSidebarBtn = document.getElementById("showSidebarBtn");

// Upside Down Logic Elements
const fixBtn = document.getElementById("fixBtn");

// State
let currentChatId = null;
let currentChatTitle = "New Chat"; 
let currentChatType = 'chat'; // 'chat' or 'design'
let chatHistory = [];
let isLoggedIn = false;
let isGenerating = false;
let abortController = null;
let currentMode = 'efficient';
let isPlusUser = false;
let attachedFiles = [];
let isSidebarReloading = false;
let gravityIntervals = []; // Store intervals to stop floating later

// SVG Icons
const ICON_SEND = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>`;
const ICON_STOP = `<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="6" y="6" width="12" height="12" rx="2"></rect></svg>`;
const ICON_FILE = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>`;
const ICON_CLOSE = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`;

document.addEventListener("DOMContentLoaded", async () => {
    loadTheme(); 
    await checkLoginStatus();
    currentChatId = generateUUID();
    currentChatTitle = "New Chat"; 
    
    // [FIX] Load sidebar if ANY of the lists exist
    if (historyListEl || projectListEl || designHistoryListEl) loadSidebar();
    
    // NEW: Load greeting if we are on the design page
    if (designGreeting) loadDesignGreeting();
    
    if (promptInput) promptInput.focus();
    if (designPromptInput) designPromptInput.focus();
    
    // --- NEW MOBILE LOGIC START ---
    // If on mobile, force sidebars to start COLLAPSED so content is visible
    if (window.innerWidth <= 768) {
        if (mainSidebar) mainSidebar.classList.add('collapsed');
        if (codeCanvas) {
            codeCanvas.classList.add('collapsed');
            if (openCodeCanvasBtn) openCodeCanvasBtn.classList.add('rotated');
        }
    }
    // --- NEW MOBILE LOGIC END ---
    
    // Initialize Left Sidebar Toggle Logic
    if (closeSidebarBtn && mainSidebar) {
        closeSidebarBtn.addEventListener('click', () => {
            mainSidebar.classList.add('collapsed');
        });
    }
    if (showSidebarBtn && mainSidebar) {
        showSidebarBtn.addEventListener('click', () => {
            mainSidebar.classList.remove('collapsed');
        });
    }

    // Initialize Right Sidebar Code Canvas Toggle Logic
    if (codeCanvas && openCodeCanvasBtn) {
        const toggleRightSidebar = () => {
            // Toggle collapsed state
            codeCanvas.classList.toggle("collapsed");
            
            // Check if it is now collapsed
            const isNowCollapsed = codeCanvas.classList.contains("collapsed");
            
            // If collapsed, add 'rotated'. If open, remove 'rotated'.
            openCodeCanvasBtn.classList.toggle("rotated", isNowCollapsed);
        };
        // Arrow toggles open/close
        openCodeCanvasBtn.addEventListener('click', toggleRightSidebar);

        // Initial state: Closed (collapsed), arrow rotated
        // Note: The mobile logic above already handles initial state on mobile.
        if (window.innerWidth > 768) {
            codeCanvas.classList.add("collapsed");
            openCodeCanvasBtn.classList.add("rotated");
        }
        
        // FORCE DISPLAY: Ensure button is visible (overrides any lingering inline styles)
        openCodeCanvasBtn.style.display = 'flex';
    }
    
    // Fallback if elements missing for right sidebar
    if (collapseCodeCanvas && !openCodeCanvasBtn) {
        collapseCodeCanvas.addEventListener('click', () => {
            const rs = document.querySelector('.right-sidebar');
            if (rs) rs.style.display = rs.style.display === 'none' ? 'flex' : 'none';
        });
    }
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
            if(projectListEl) projectListEl.innerHTML = "";
            if(designHistoryListEl) designHistoryListEl.innerHTML = "";
            
            if(messagesEl) messagesEl.innerHTML = "";
            showEmptyState(true);
            chatHistory = [];
            currentChatId = generateUUID();
            currentChatTitle = "New Chat";
            refreshCodeCanvas(); // Clear canvas
            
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
    try {
        const res = await fetch('/api/health?t=' + Date.now());
        if(res.ok) {
            const data = await res.json();
            if(data.user) {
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
                if(openAuthBtn) openAuthBtn.style.display = 'flex';
                if(userTopProfile) userTopProfile.style.display = 'none';
            }
        }
    } catch(e) {}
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
            enterDesignMode();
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

/* =============================================================================
  FILE UPLOAD LOGIC
  =============================================================================
*/
if (uploadBtn && fileInput) {
    uploadBtn.addEventListener("click", () => {
        fileInput.click();
    });
    
    fileInput.addEventListener("change", async (e) => {
        const files = Array.from(e.target.files);
        if (files.length === 0) return;

        for (const file of files) {
            if (file.size > 10 * 1024 * 1024) {
                alert(`File ${file.name} is too large (max 10MB)`);
                continue;
            }
            if (attachedFiles.some(f => f.name === file.name)) continue;
            
            // IGNORE IMAGES
            if (file.type.startsWith('image/')) {
                alert(`Image analysis is disabled. Skipping ${file.name}`);
                continue;
            }

            const fileObj = {
                name: file.name,
                type: 'text',
                content: null
            };
            
            attachedFiles.push(fileObj);
            const reader = new FileReader();
            
            reader.onload = (ev) => {
                fileObj.content = ev.target.result;
                renderAttachments();
            };
            reader.readAsText(file);
        }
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
            
            const nameContainer = document.createElement("div");
            nameContainer.style.display = "flex";
            nameContainer.style.alignItems = "center";
            nameContainer.style.gap = "6px";
            
            const name = document.createElement("span");
            name.textContent = file.name;
            nameContainer.appendChild(name);
            
            const remove = document.createElement("span");
            remove.className = "attachment-remove";
            remove.innerHTML = ICON_CLOSE;
            remove.onclick = () => {
                attachedFiles.splice(index, 1);
                renderAttachments();
            };
            
            chip.appendChild(icon);
            chip.appendChild(nameContainer);
            chip.appendChild(remove);
            attachmentArea.appendChild(chip);
        });
    } else {
        attachmentArea.classList.remove("show");
    }
}

async function loadSidebar() {
    // [FIX] Abort only if ALL possible lists are missing
    if(!historyListEl && !projectListEl && !designHistoryListEl) return;
    
    if (isSidebarReloading) return;
    isSidebarReloading = true;
    
    let savedChats = [];

    try {
        if (isLoggedIn) {
            const res = await fetch('/api/history');
            if(res.ok) savedChats = await res.json();
        } else {
            const raw = localStorage.getItem("archimedes_chats");
            if(raw) savedChats = JSON.parse(raw);
        }
    } catch(e) { 
        console.error("Fetch history error", e); 
    } finally {
        isSidebarReloading = false;
    }

    // [FIX] Clear whatever lists exist
    if(historyListEl) historyListEl.innerHTML = ""; 
    if(projectListEl) projectListEl.innerHTML = "";
    if(designHistoryListEl) designHistoryListEl.innerHTML = "";

    const seenIds = new Set();
    
    savedChats.forEach(chat => {
        if (seenIds.has(chat.chatId)) return;
        seenIds.add(chat.chatId);

        const div = document.createElement("div");
        div.className = "history-item";
        if(chat.chatId === currentChatId) div.classList.add("active");
        
        div.textContent = (chat.title && chat.title.trim() !== "") ? chat.title : "Untitled";
        div.onclick = () => loadConversation(chat.chatId);

        // [FIX] Route logic based on page and chat type
        if (chat.type === 'design') {
            if (projectListEl) projectListEl.appendChild(div);
            if (designHistoryListEl) designHistoryListEl.appendChild(div);
        } else {
            if (historyListEl) historyListEl.appendChild(div);
        }
    });
    
    // Show empty state if needed for index.html project list
    if (projectListEl && projectListEl.children.length === 0) {
        projectListEl.innerHTML = `<div style="padding:10px 12px; color:#8e8ea0; font-size:13px; font-style:italic;">No saved designs</div>`;
    }
}

async function saveCurrentChat(newTitle = null) {
    if(!currentChatId) return;

    if (newTitle) {
        currentChatTitle = newTitle.replace(/^["']|["']$/g, '').trim();
    }

    const chatData = {
        chatId: currentChatId,
        title: currentChatTitle, 
        history: chatHistory,
        updated_at: new Date().toISOString(),
        type: currentChatType // SAVE TYPE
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
            chats[index].title = currentChatTitle; 
            chats[index].history = chatHistory;
            chats[index].updated_at = chatData.updated_at;
            chats[index].type = currentChatType;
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

    let data = null;

    if(isLoggedIn) {
        const res = await fetch(`/api/history/${chatId}`);
        if(res.ok) data = await res.json();
    } else {
        const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        data = chats.find(c => c.chatId === chatId);
    }

    if(data) {
        // --- SWITCH MODES BASED ON TYPE ---
        if (data.type === 'design') {
            await enterDesignMode();
        } else {
            exitDesignMode();
        }

        // Set global variables AFTER mode switch
        currentChatId = chatId;
        chatHistory = data.history || [];
        currentChatTitle = data.title || "New Chat";
        currentChatType = data.type || 'chat';
        
        attachedFiles = []; 
        renderAttachments();
        
        // Populate appropriate message container
        const targetEl = data.type === 'design' ? designMessagesEl : messagesEl;
        if(targetEl) {
            targetEl.innerHTML = "";
            targetEl.classList.remove("empty");
            
            chatHistory.forEach(msg => {
                appendMessage(msg.content, msg.role);
            });
            targetEl.scrollTo({ top: targetEl.scrollHeight, behavior: 'smooth' });
        }
        
        // REFRESH CANVAS ON LOAD
        refreshCodeCanvas();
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
        currentChatTitle = "New Chat"; 
        currentChatType = 'chat'; // Reset type
        
        refreshCodeCanvas(); // Clear canvas
        
        if(promptInput) promptInput.focus();
        loadSidebar();
    });
}

// ADD THIS BLOCK
if(newDesignBtn) {
    newDesignBtn.addEventListener("click", () => {
        if (isGenerating) return;
        
        // 1. Reset the UI to empty state
        if(designMessagesEl) {
            designMessagesEl.classList.add("empty");
            designMessagesEl.innerHTML = `
                <div class="empty-state">
                    <div class="logo-glow-container"><img src="logo-plus.png" alt="" class="empty-logo"
                    /></div>
                    <h2 id="designGreeting">Build Your Own Intelligence.</h2>
                    <p style="color: var(--text-muted); margin-top: 10px;">Describe the AI specialist you wish to
                    create.</p>
                </div>
            `;
        }
        
        // Re-bind the greeting element since we just overwrote the HTML
        const newGreeting = document.getElementById("designGreeting");
        if(newGreeting) loadDesignGreeting();
        
        // 2. Clear Prompt
        if(designPromptInput) designPromptInput.value = "";
        
        // 3. Reset State Variables
        chatHistory = [];
        currentChatId = generateUUID();
        currentChatTitle = "New Model";
        currentChatType = 'design';
        
        // 4. Clear Code Canvas
        refreshCodeCanvas();
        
        // 5. Focus Input
        if(designPromptInput) designPromptInput.focus();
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
        
        // Update canvas if stopped mid-stream
        refreshCodeCanvas();
    }
}

async function onSubmit(e){
  e.preventDefault();
  if (isGenerating) return;

  let rawInput = promptInput.value.trim();
  let enhancedPrompt = rawInput;
  let hasContent = !!rawInput;

  const textFiles = attachedFiles.filter(f => f.type === 'text');
  if (textFiles.length > 0) {
      const fileBlock = textFiles.map(f => 
          `\n\nFile: ${f.name}\n\`\`\`\n${f.content}\n\`\`\`\n`
      ).join("");
      enhancedPrompt = (enhancedPrompt ? enhancedPrompt : "Analyze the attached files.") + fileBlock;
      hasContent = true;
  }

  if (!hasContent) return;

  updateButtonState('loading');
  abortController = new AbortController();

  let userDisplay = rawInput || "Analyze the attached files.";
  if (attachedFiles.length > 0) {
      userDisplay += ` <br><span style="font-size:11px; opacity:0.7;">[Attached: ${attachedFiles.map(f=>f.name).join(', ')}]</span>`;
  }

  appendMessage(userDisplay, "user");
  chatHistory.push({ role: "user", content: enhancedPrompt });
  
  promptInput.value = "";
  attachedFiles = [];
  renderAttachments();
  
  showEmptyState(false); 

  // --- STANDARD MODE: ADD THINKING UI ---
  const botMsgDiv = appendMessage("", "bot");
  
  const thinkingHTML = `
      <div class="thinking-container" onclick="this.classList.toggle('expanded')">
          <div class="thinking-header">
              <div class="thinking-icon">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path></svg>
              </div>
              <div class="thinking-label">Initializing design process...</div>
              <div class="thinking-chevron">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
              </div>
          </div>
          <div class="thinking-body"></div>
      </div>
      <div class="message-content"></div>
  `;
  botMsgDiv.innerHTML = thinkingHTML;

  const thinkingContainer = botMsgDiv.querySelector('.thinking-container');
  const thinkingLabel = botMsgDiv.querySelector('.thinking-label');
  const thinkingBody = botMsgDiv.querySelector('.thinking-body');
  const messageContent = botMsgDiv.querySelector('.message-content');
  const thinkingIcon = botMsgDiv.querySelector('.thinking-icon');
  // ------------------------------------

  try {
    const historyPayload = chatHistory.slice(0, -1).slice(-8);

    const response = await fetch(apiBase + "/api/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ 
          prompt: enhancedPrompt, 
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
    let isCodeMode = currentMode === 'efficient'; // Assume efficient uses code logic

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
             if (!isCodeMode) {
                 // For simple chat mode, just update the label in the thinking container
                 thinkingLabel.textContent = "… " + data.status;
             } else {
                 // For code mode, update the status AND log it to thinking body
                 thinkingLabel.textContent = data.status.replace("...", "");
                 const step = document.createElement("div");
                 step.className = "thinking-step";
                 step.innerHTML = `<span>›</span> <span>${data.status}</span>`;
                 thinkingBody.appendChild(step);
                 if (thinkingContainer.classList.contains('expanded')) {
                     thinkingBody.scrollTop = thinkingBody.scrollHeight;
                 }
             }
          }
          else if (data.thinking) {
              // Append raw stream to thinking body (Draft/Critic output)
              // Only relevant in the multi-step code mode
              if (isCodeMode) {
                  thinkingBody.appendChild(document.createTextNode(data.thinking));
                  if (thinkingContainer.classList.contains('expanded')) {
                      thinkingBody.scrollTop = thinkingBody.scrollHeight;
                  }
              }
          }
          else if (data.chunk) {
            if (isFirstChunk) {
              // Hide the thinking container if the final output is simple chat (speed mode)
              if (!isCodeMode) {
                  botMsgDiv.innerHTML = "";
              } else {
                  thinkingLabel.textContent = "Design Complete";
                  thinkingIcon.style.animation = 'none';
                  thinkingIcon.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4D6BFE" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
              }
              isFirstChunk = false;
            }
            finalFullText += data.chunk;
            const frag = renderMessageContent(finalFullText);
            
            // Only update the message-content div if in code mode, otherwise overwrite botMsgDiv
            if (isCodeMode) {
                messageContent.innerHTML = "";
                messageContent.appendChild(frag);
            } else {
                botMsgDiv.innerHTML = "";
                botMsgDiv.appendChild(frag);
            }

            messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
            
            // --- ADDED: Update canvas during streaming ---
            refreshCodeCanvas(finalFullText); 
            // ------------------------------------------
          }
          else if (data.title) {
              saveCurrentChat(data.title); 
          }
          else if (data.error) {
             // Handle error inside the correct message container
             if (isCodeMode) {
                 messageContent.innerHTML += `<br><span style="color:#ff4d4d">Error: ${data.error}</span>`;
             } else {
                 botMsgDiv.innerHTML += `<br><span style="color:#ff4d4d">Error: ${data.error}</span>`;
             }
             
          }
        } catch (err) { console.error("Stream parse error", err); }
      }
    }
    
    // Hide the thinking container entirely if we were in simple chat mode (speed)
    if (!isCodeMode) {
         thinkingContainer.style.display = 'none';
    }


    chatHistory.push({ role: "bot", content: finalFullText });
    saveCurrentChat(null); 
    
    // UPDATE CANVAS WITH GENERATED CODE (Final Check)
    refreshCodeCanvas();

  } catch(err){
    if (err.name === 'AbortError') {
        // Only show stop message once in the final output area
        if (isCodeMode) {
             messageContent.innerHTML += "<br><span style='color:#8e8ea0; font-size:12px'>Generation stopped.</span>";
        } else {
             botMsgDiv.innerHTML += "<br><span style='color:#8e8ea0; font-size:12px'>Generation stopped.</span>";
        }
        
    } else {
        console.error("Submit error", err);
        // Fallback error message
        const targetEl = isCodeMode ? messageContent : botMsgDiv;
        targetEl.innerHTML += "<br><span style='color:#ff4d4d'>Server error or connection lost.</span>";
    }
    
    // Auto-expand the thinking box on failure for debugging
    if (isCodeMode && thinkingContainer) thinkingContainer.classList.add('expanded');
    
  } finally {
    updateButtonState('idle');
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

/* app.js - REPLACED renderMessageContent function */
function renderMessageContent(text) {
  const frag = document.createDocumentFragment();
  // Regex to find complete code blocks (```...```) or file artifacts (```filename...)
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

    const infoString = match[1] ? match[1].trim() : 'Code Snippet';
    const codeText = match[2].replace(/\n$/, ""); 

    // --- MODIFIED LOGIC START ---
    
    // Check if it is instructions.txt
    if (infoString.toLowerCase().includes('instructions')) {
        // Render directly in chat using normal formatting
        const instructionDiv = document.createElement("div");
        // Using formatText ensures it respects newlines and basic markdown
        instructionDiv.innerHTML = formatText(codeText);
        frag.appendChild(instructionDiv);
    } else {
        // It's a code block - move to canvas
        const placeholder = document.createElement("div");
        placeholder.className = "code-placeholder-in-chat";
        placeholder.innerHTML = `
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="9 18 15 12 9 6"></polyline>
            </svg>
            <span>${escapeHtml(infoString)} moved to Code Canvas</span>
        `;
        placeholder.onclick = () => {
            // Automatically open the sidebar when the user clicks the placeholder
            if (codeCanvas && codeCanvas.classList.contains("collapsed")) {
                if(openCodeCanvasBtn) openCodeCanvasBtn.click();
            }
        };
        frag.appendChild(placeholder);
    }
    
    // --- MODIFIED LOGIC END ---
    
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
          // Do not display partial code blocks in chat during streaming
      } else {
          const div = document.createElement("div");
          div.innerHTML = formatText(remainder); 
          frag.appendChild(div);
      }
  }
  return frag;
}

// NOTE: The original functions createFileArtifactElement and createCodeBlockElement 
// are no longer used by renderMessageContent but are kept in case they are 
// referenced elsewhere (like in a potential future manual display logic).
// I will keep the original implementation below for completeness, although
// they should be optimized or removed if confirmed unused by the new logic.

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
      // For a new bot message, start with a minimal container structure
      const msgContent = document.createElement('div');
      msgContent.className = 'message-content';
      msgContent.appendChild(renderMessageContent(text));
      div.appendChild(msgContent);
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

// --- Design Mode Logic ---

// NEW: Function to load greeting separately
async function loadDesignGreeting() {
    try {
        const res = await fetch('/api/greetings');
        if (res.ok) {
            const data = await res.json();
            
            if (designGreeting) {
                // Set text first
                designGreeting.textContent = data.greeting;
                
                // --- EASTER EGG LOGIC ---
                const subText = document.querySelector("#designGreeting + p");
                
                if (data.greeting === "What If - Upside Down") {
                    document.body.classList.add("inverted-mode");
                    if (fixBtn) fixBtn.style.display = "flex";
                    if (subText) {
                        subText.textContent = "Maybe Everything could be fixed";
                        subText.classList.add("text-normal");
                    }
                } 
                else if (data.greeting === "What If - Mirror World") {
                    document.body.classList.add("mirror-mode");
                    if (fixBtn) {
                        fixBtn.style.display = "flex";
                        fixBtn.textContent = "Shatter Mirror"; 
                    }
                    if (subText) {
                        subText.textContent = "Objects in mirror are closer than they appear";
                    }
                }
                /* --- START ZERO GRAVITY ADDITION --- */
                else if (data.greeting === "ZERO GRAVITY") {
                    // *** FIX: Add the class so the fixBtn check works ***
                    document.body.classList.add("zero-gravity-mode");

                    if (fixBtn) {
                        fixBtn.style.display = "flex";
                        fixBtn.textContent = "Restore Gravity";
                        fixBtn.style.zIndex = "99999"; 
                    }
                    if (subText) {
                        subText.textContent = "Hold on to something!";
                    }
                    
                    // Clear any existing intervals just in case
                    gravityIntervals.forEach(clearInterval);
                    gravityIntervals = [];

                    const targets = document.querySelectorAll('.btn, .brand-logo, .history-item, .message, input, h1, h2, svg, img, .model-option');
                    
                    targets.forEach(el => {
                        if (el === fixBtn || el.contains(fixBtn)) return; 
                        
                        const rect = el.getBoundingClientRect();
                        
                        // Save original style
                        if (!el.dataset.origStyle) {
                             el.dataset.origStyle = el.getAttribute('style') || '';
                        }
                        
                        // --- SAVE HOME COORDINATES FOR SLOW RESTORE ---
                        el.dataset.homeX = rect.left;
                        el.dataset.homeY = rect.top;
                        // ----------------------------------------------
                        
                        el.style.width = rect.width + 'px';
                        el.style.height = rect.height + 'px';
                        el.style.position = 'fixed';
                        el.style.left = rect.left + 'px';
                        el.style.top = rect.top + 'px';
                        el.style.margin = '0'; 
                        el.style.zIndex = '50';
                        
                        // Randomized duration for each element
                        const duration = (3 + Math.random() * 3); // 3 to 6s
                        el.style.transition = `all ${duration}s ease-in-out`; 
                        
                        const move = () => {
                            const destX = Math.random() * (window.innerWidth - rect.width);
                            const destY = Math.random() * (window.innerHeight - rect.height);
                            const rotate = (Math.random() * 360) - 180;
                            
                            el.style.left = destX + 'px';
                            el.style.top = destY + 'px';
                            el.style.transform = `rotate(${rotate}deg)`;
                            el.style.opacity = '0.9'; 
                        };
                        
                        // Move immediately
                        setTimeout(move, 50);
                        
                        // Keep moving loop
                        const id = setInterval(move, duration * 1000);
                        gravityIntervals.push(id);
                    });

                    // 1 Minute Limit: Auto-reset
                    const autoStop = setTimeout(() => {
                        resetEasterEggs();
                        if(designGreeting) designGreeting.textContent = "Build Your Own Intelligence.";
                        if(subText) subText.textContent = "Describe the AI specialist you wish to create.";
                    }, 60000); // 60 seconds
                    
                    gravityIntervals.push(autoStop);
                }
                /* --- END ZERO GRAVITY ADDITION --- */
                else {
                    resetEasterEggs();
                }
            }
        }
    } catch (e) {
        console.error("Could not load greetings", e);
    }
}

function resetEasterEggs() {
    document.body.classList.remove("inverted-mode");
    document.body.classList.remove("mirror-mode"); 
    document.body.classList.remove("zero-gravity-mode");
    
    /* --- START ZERO GRAVITY RESET --- */
    // 1. Clear all animation loops
    gravityIntervals.forEach(id => clearInterval(id));
    gravityIntervals = [];

    // 2. Animate elements back to original positions slowly
    const targets = document.querySelectorAll('*');
    targets.forEach(el => {
        if (el.dataset.origStyle !== undefined && el.dataset.homeX) {
            // Overwrite the random drift transition with a focused restore transition
            el.style.transition = 'all 1.5s cubic-bezier(0.25, 1, 0.5, 1)';
            el.style.left = el.dataset.homeX + 'px';
            el.style.top = el.dataset.homeY + 'px';
            el.style.transform = 'rotate(0deg)';
            el.style.opacity = '1';
        }
    });

    // 3. Wait for the transition to finish, then snap back to layout
    setTimeout(() => {
        targets.forEach(el => {
            if (el.dataset.origStyle !== undefined) {
                el.setAttribute('style', el.dataset.origStyle);
                delete el.dataset.origStyle;
                delete el.dataset.homeX;
                delete el.dataset.homeY;
            }
        });
    }, 1500); // Matches the 1.5s transition above
    /* --- END ZERO GRAVITY RESET --- */
    
    if (fixBtn) {
        fixBtn.style.display = "none";
        fixBtn.textContent = "Fix Everything"; 
    }
    
    const subText = document.querySelector("#designGreeting + p");
    if (subText) {
        subText.textContent = "Describe the AI specialist you wish to create.";
        subText.classList.remove("text-normal");
    }
}

if (fixBtn) {
    fixBtn.addEventListener("click", () => {
        // --- DETERMINE MESSAGE BASED ON ACTIVE MODE ---
        let msg = "Build Your Own Intelligence."; // Default fallback

        if (document.body.classList.contains("inverted-mode")) {
            msg = "World orientation restored.";
        } else if (document.body.classList.contains("mirror-mode")) {
            msg = "Mirror shattered. Reality stabilized.";
        } else if (document.body.classList.contains("zero-gravity-mode")) {
            msg = "Gravity checked out, I'm back.";
        }

        resetEasterEggs();
        
        // --- UPDATE TEXT ON CLICK WITH TIMEOUT ---
        // Wait 1.6s for the animation (1.5s) to finish and styles to clear
        setTimeout(() => {
            if(designGreeting) designGreeting.textContent = msg;
        }, 1600);
        
        // Note: resetEasterEggs() already handles the subText restoration.
    });
}


async function enterDesignMode() {
    if(!chatArea || !designArea) return; 
    
    // --- NEW: Handle State Switch ---
    currentChatType = 'design';
    // Don't reset chat ID immediately if we are loading an existing one
    // But if we are entering from "New", we should reset.
    // The "Design a new AI" button calls this, so let's reset for a new session.
    // loadConversation calls this too, but it sets currentChatId AFTER calling this.
    
    chatArea.style.display = 'none';
    if(composerArea) composerArea.style.display = 'none'; 
    designArea.style.display = 'flex'; 
    
    if(historyListEl) historyListEl.style.display = 'none';
    if(projectListEl) projectListEl.style.display = 'flex';
    
    if(sidebarLabel) sidebarLabel.textContent = "Previous Projects";
    
    // Use the new function to load the greeting
    loadDesignGreeting(); 
}

function exitDesignMode() {
    if(!chatArea || !designArea) return;

    currentChatType = 'chat'; // Reset type

    designArea.style.display = 'none';
    chatArea.style.display = 'block';
    if(composerArea) composerArea.style.display = 'flex';
    
    if(projectListEl) projectListEl.style.display = 'none';
    if(historyListEl) historyListEl.style.display = 'flex'; 
    
    if(sidebarLabel) sidebarLabel.textContent = "Recent Chats";
}

if (designPromptForm) {
    designPromptForm.addEventListener("submit", onDesignSubmit);
}

/* app.js - REPLACED onDesignSubmit function for thinking UI */
async function onDesignSubmit(e) {
    e.preventDefault();
    if (isGenerating) return;
    
    const text = designPromptInput.value.trim();
    if (!text) return;

    // --- NEW: Reset for new design session if empty ---
    if (designMessagesEl.classList.contains("empty")) {
        designMessagesEl.classList.remove("empty");
        designMessagesEl.innerHTML = "";
        
        currentChatId = generateUUID();
        chatHistory = []; 
        currentChatTitle = text.substring(0, 30) + (text.length > 30 ? "..." : ""); 
        currentChatType = 'design';
    }

    designPromptInput.value = "";
    
    // 1. User Message
    const userDiv = document.createElement("div");
    userDiv.className = "message user";
    userDiv.textContent = text;
    designMessagesEl.appendChild(userDiv);
    designMessagesEl.scrollTo({ top: designMessagesEl.scrollHeight, behavior: 'smooth' });
    chatHistory.push({ role: "user", content: text });

    // 2. Bot Message Container
    const botDiv = document.createElement("div");
    botDiv.className = "message bot";
    
    // --- THINKING UI STRUCTURE ---
    const thinkingHTML = `
        <div class="thinking-container" onclick="this.classList.toggle('expanded')">
            <div class="thinking-header">
                <div class="thinking-icon">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path></svg>
                </div>
                <div class="thinking-label">Initializing design process...</div>
                <div class="thinking-chevron">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
            </div>
            <div class="thinking-body"></div>
        </div>
        <div class="message-content"></div>
    `;
    botDiv.innerHTML = thinkingHTML;
    designMessagesEl.appendChild(botDiv);

    // References to the inner elements we just created
    const thinkingContainer = botDiv.querySelector('.thinking-container');
    const thinkingLabel = botDiv.querySelector('.thinking-label');
    const thinkingBody = botDiv.querySelector('.thinking-body');
    const messageContent = botDiv.querySelector('.message-content');
    const thinkingIcon = botDiv.querySelector('.thinking-icon');

    isGenerating = true;
    if (designSendBtn) designSendBtn.innerHTML = ICON_STOP;
    
    abortController = new AbortController();

    try {
        const response = await fetch(apiBase + "/api/ask", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ 
                prompt: text, 
                history: [], 
                mode: 'design' 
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
                        // --- UPDATE THINKING UI ---
                        // Update the header label to show current step briefly
                        thinkingLabel.textContent = data.status.replace("...", "");
                        
                        // Append log line to the hidden body
                        const step = document.createElement("div");
                        step.className = "thinking-step";
                        step.innerHTML = `<span>›</span> <span>${data.status}</span>`;
                        thinkingBody.appendChild(step);
                        
                        // Auto-scroll the hidden log if it's open
                        if (thinkingContainer.classList.contains('expanded')) {
                            thinkingBody.scrollTop = thinkingBody.scrollHeight;
                        }
                    } 
                    else if (data.thinking) {
                        // Append raw stream to thinking body (Draft/Critic output)
                        thinkingBody.appendChild(document.createTextNode(data.thinking));
                        
                        // Auto-scroll the hidden log if it's open
                        if (thinkingContainer.classList.contains('expanded')) {
                            thinkingBody.scrollTop = thinkingBody.scrollHeight;
                        }
                    } 
                    else if (data.chunk) {
                        // --- SHOW FINAL CONTENT ---
                        if (isFirstChunk) {
                             thinkingLabel.textContent = "Design Complete";
                             thinkingIcon.style.animation = 'none';
                             thinkingIcon.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4D6BFE" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
                             isFirstChunk = false;
                        }
                        
                        finalFullText += data.chunk;
                        
                        messageContent.innerHTML = ""; 
                        messageContent.appendChild(renderMessageContent(finalFullText));
                        
                        designMessagesEl.scrollTo({ top: designMessagesEl.scrollHeight, behavior: 'smooth' });
                        refreshCodeCanvas(finalFullText);
                    }
                } catch (err) { console.error(err); }
            }
        }
        
        // 3. Save Final Bot Message to History
        chatHistory.push({ role: "bot", content: finalFullText });
        
        // 4. Trigger Save (Using the user prompt as title for now)
        saveCurrentChat(currentChatTitle);

    } catch (err) {
        if (err.name !== 'AbortError') {
            messageContent.innerHTML += `<br><span style="color:#ff4d4d">Error: ${err.message}</span>`;
            thinkingIcon.style.animation = 'none';
            thinkingLabel.textContent = "Design Failed (Click for Details)";
            thinkingContainer.classList.add('expanded'); // Auto-expand on error
        }
    } finally {
        isGenerating = false;
        if (designSendBtn) designSendBtn.innerHTML = ICON_SEND;
        abortController = null;
        refreshCodeCanvas();
    }
}


// ---------- NEW: Code Canvas Logic (The rest of app.js) ----------

/* app.js - REPLACED refreshCodeCanvas function */
function refreshCodeCanvas(streamingContent = null) {
    if (!codeCanvasList) return;
    
    // Clear list
    codeCanvasList.innerHTML = "";
    
    const blocks = [];
    // Regex to find all code blocks: ```filename ... code ... ```
    const codeBlockRegex = /```([^\n]*)\n?([\s\S]*?)```/g;
    
    // 1. Process Historical Messages
    chatHistory.forEach(msg => {
        if (msg.role === 'bot') {
            let match;
            codeBlockRegex.lastIndex = 0;
            while ((match = codeBlockRegex.exec(msg.content)) !== null) {
                // --- IGNORE INSTRUCTIONS.TXT IN SIDEBAR ---
                if (match[1] && match[1].toLowerCase().includes('instructions')) continue;
                parseAndPushBlock(match, blocks);
            }
        }
    });

    // 2. Process Current Streaming Message (if any)
    if (streamingContent) {
        let match;
        codeBlockRegex.lastIndex = 0;
        while ((match = codeBlockRegex.exec(streamingContent)) !== null) {
            // --- IGNORE INSTRUCTIONS.TXT IN SIDEBAR ---
            if (match[1] && match[1].toLowerCase().includes('instructions')) continue;
            parseAndPushBlock(match, blocks);
        }
    }

    if (blocks.length === 0) {
        codeCanvasList.innerHTML = `<div style="padding:10px; color:#6b7280; font-size:12px; font-style:italic;">No code generated yet.</div>`;
        return;
    }

    // Auto-open sidebar if it's collapsed and we have code
    if (codeCanvas && codeCanvas.classList.contains("collapsed") && blocks.length > 0) {
        // Only auto-open on desktop, keep it less intrusive on mobile unless user clicked a placeholder
        if (window.innerWidth > 768 && openCodeCanvasBtn) {
            openCodeCanvasBtn.click();
        }
    }

    // Render blocks in Sidebar
    blocks.forEach((block) => {
        const fileWrap = document.createElement('div');
        fileWrap.className = 'code-file';
        
        const header = document.createElement('div');
        header.className = 'file-header';
        
        const name = document.createElement('div');
        name.className = 'file-name';
        name.textContent = block.name;
        
        const actions = document.createElement('div');
        actions.className = 'file-actions';
        
        const viewBtn = document.createElement('button');
        viewBtn.className = 'btn subtle small';
        viewBtn.textContent = 'Full Screen';
        viewBtn.onclick = () => openFileModal(block.name, block.code);
        
        const copyBtn = document.createElement('button');
        copyBtn.className = 'btn subtle small';
        copyBtn.textContent = 'Copy';
        copyBtn.onclick = async () => {
            try { 
                await navigator.clipboard.writeText(block.code);
                copyBtn.textContent = "Copied";
                setTimeout(() => copyBtn.textContent = "Copy", 2000);
            } catch(e) {}
        };
        
        actions.appendChild(viewBtn);
        actions.appendChild(copyBtn);
        
        header.appendChild(name);
        header.appendChild(actions);
        
        const snippet = document.createElement('div');
        snippet.className = 'code-snippet';
        
        // --- HIGHLIGHTING LOGIC START ---
        const pre = document.createElement('pre');
        const codeEl = document.createElement('code');
        
        // Apply Language Class
        if (block.lang && block.lang !== 'txt') {
             codeEl.className = `language-${block.lang}`;
        }
        
        // Slice content for preview to avoid massive rendering in sidebar
        const previewContent = block.code.split('\n').slice(0, 50).join('\n');
        codeEl.textContent = previewContent;
        
        pre.appendChild(codeEl);
        snippet.appendChild(pre);

        // TRIGGER HIGHLIGHT.JS
        if (window.hljs) {
            hljs.highlightElement(codeEl);
        }
        // --- HIGHLIGHTING LOGIC END ---

        fileWrap.appendChild(header);
        fileWrap.appendChild(snippet);
        codeCanvasList.appendChild(fileWrap);
    });
}

function parseAndPushBlock(match, blocksArray) {
    const infoLine = match[1] ? match[1].trim() : "Snippet";
    const code = match[2];
    
    // Prevent duplicates if streaming sends partials (simple check)
    // In a real stream, we rebuild the list every frame, so duplicates aren't an issue here.
    
    let filename = infoLine;
    if (infoLine.includes(' ')) {
       const parts = infoLine.split(' ');
       const filePart = parts.find(p => p.includes('.'));
       filename = filePart || infoLine; 
    }
    
    blocksArray.push({
        name: filename,
        code: code.trim(),
        lang: infoLine.split(' ')[0] || 'txt'
    });
}


function escapeHtml(unsafe) {
    return unsafe.replace(/[&<>"']/g, function(m) {
      return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":"&#039;"})[m];
    });
}