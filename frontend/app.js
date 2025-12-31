/* app.js — Streaming, History, Persistence, Highlighting, File Artifacts, Settings & Theme */

const apiBase = ""; 

// DOM Elements
const messagesEl = document.getElementById("messages");
const chatArea = document.getElementById("chatArea");
const promptForm = document.getElementById("promptForm");
const promptInput = document.getElementById("promptInput");
const newBtn = document.getElementById("newBtn");
const historyListEl = document.getElementById("historyList");
const mainGreeting = document.getElementById("mainGreeting");

// Search Elements
const searchBtn = document.getElementById("searchBtn");
const searchInput = document.getElementById("searchInput");

// Top Right Profile Elements
const userTopProfile = document.getElementById("user-top-profile");
const userAvatar = document.getElementById("user-avatar");
const topDisplayName = document.getElementById("top-display-name");

const openAuthBtn = document.getElementById("openAuthBtn");
const sendBtn = document.getElementById("sendBtn");

// Modals
const fileModal = document.getElementById("fileModal");
const fileModalTitle = document.getElementById("fileModalTitle");
const fileModalCode = document.getElementById("fileModalCode");
const closeFileModalBtn = document.getElementById("closeFileModalBtn");
const closeFileModalOverlay = document.getElementById("closeFileModalOverlay");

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
const codeCanvas = document.getElementById("codeCanvas"); 
const openCodeCanvasBtn = document.getElementById("toggleCodeCanvasBtn");

// Sidebar Toggle Elements
const mainSidebar = document.getElementById("mainSidebar");
const closeSidebarBtn = document.getElementById("closeSidebarBtn");
const showSidebarBtn = document.getElementById("showSidebarBtn");

// Upside Down Logic Elements
const fixBtn = document.getElementById("fixBtn");

// State
let currentChatId = null;
let currentChatTitle = "New Chat"; 
let chatHistory = [];
let isLoggedIn = false;
let currentUserEmail = null; // Stored globally for permission checks
let isGenerating = false;
let abortController = null;
let currentMode = 'momentum'; 
let attachedFiles = [];
let isSidebarReloading = false;
let gravityIntervals = []; 
let lastRequestParams = null; 
let isSeamlessContinue = false; 
let lastGenerationState = 'none'; // 'completed', 'stopped', 'none'

// --- SPEECH RECOGNITION STATE ---
let isRecording = false;
let recognition = null;
let silenceTimer = null; 
let baseInputText = "";  

// --- ANCIENT MANUSCRIPT EFFECT VARIABLES ---
let rollingTextInterval = null;
const ancientChars = "αβγδεζηθικλμνξοπρστυφχψωΣΔΦΩΠΨ☤☥∞∫∂∇ᚠᚢᚦᚨᚱᚲ";

// SVG Icons
const ICON_SEND = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5"></path><polyline points="5 12 12 5 19 12"></polyline></svg>`;
const ICON_STOP = `<svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="6" y="6" width="12" height="12" rx="2"></rect></svg>`;
const ICON_MIC = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="23"></line><line x1="8" y1="23" x2="16" y2="23"></line></svg>`;

// New Icons for the Send Button Area
const ICON_RESTART = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M23 4v6h-6"></path><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg>`;
const ICON_CONTINUE = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="13 17 18 12 13 7"></polyline><polyline points="6 17 11 12 6 7"></polyline></svg>`;

function scrollToBottom() {
    if (chatArea) {
        chatArea.scrollTop = chatArea.scrollHeight;
        requestAnimationFrame(() => {
            chatArea.scrollTop = chatArea.scrollHeight;
        });
    }
}

document.addEventListener("DOMContentLoaded", async () => {
    loadTheme(); 
    await checkLoginStatus();
    currentChatId = generateUUID();
    currentChatTitle = "New Chat"; 
    
    if (historyListEl) loadSidebar();
    
    loadMainGreeting();
    
    if (promptInput) promptInput.focus();

    // --- REMOVE ICONS (User Request) ---
    // 1. Remove Mode Menu Icons (from dropdown options)
    const modeOptionIcons = document.querySelectorAll('.mode-option-icon');
    modeOptionIcons.forEach(el => el.style.display = 'none');
    
    // 2. Remove Mode Trigger Icon (to match the text-only style)
    const currentModeIconEl = document.getElementById("currentModeIcon");
    if (currentModeIconEl) currentModeIconEl.style.display = 'none';

    // 3. Remove Fulcrum Icon
    const fulcrumBtnEl = document.getElementById("fulcrumBtn");
    if (fulcrumBtnEl) {
        const icon = fulcrumBtnEl.querySelector('.tools-icon');
        if(icon) icon.style.display = 'none';
    }
    // ------------------------------------

    // --- INJECT MIC BUTTON BETWEEN MODE AND SEND ---
    const actionsRight = document.querySelector('.actions-right');
    if (actionsRight) {
        const micBtn = document.createElement('button');
        micBtn.id = 'micBtn';
        micBtn.className = 'btn-upload'; 
        micBtn.type = 'button'; 
        micBtn.style.marginRight = '8px'; 
        micBtn.title = 'Voice Input';
        micBtn.innerHTML = ICON_MIC;
        
        micBtn.addEventListener('click', () => {
            if (isRecording) stopRecording();
            else startRecording();
        });
        
        if (sendBtn) {
            actionsRight.insertBefore(micBtn, sendBtn);
        } else {
            actionsRight.appendChild(micBtn);
        }
    }

    // Initialize Speech
    if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        recognition = new SpeechRecognition();
        
        recognition.continuous = true; 
        recognition.interimResults = true; 
        recognition.lang = 'en-US';

        recognition.onstart = () => { resetSilenceTimer(); };
        recognition.onresult = (event) => {
            resetSilenceTimer();
            let currentSessionTranscript = '';
            for (let i = 0; i < event.results.length; ++i) {
                currentSessionTranscript += event.results[i][0].transcript;
            }
            if (promptInput) {
                const separator = (baseInputText.trim().length > 0 && currentSessionTranscript.trim().length > 0) ? " " : "";
                promptInput.value = baseInputText + separator + currentSessionTranscript;
                if (!isGenerating) updateButtonState('idle'); 
            }
        };
        recognition.onend = () => { stopRecording(); };
        recognition.onerror = (event) => { stopRecording(); };
    }

    if (promptInput) {
        // 1. Auto-resize logic
        promptInput.addEventListener("input", function() {
            this.style.height = 'auto'; 
            this.style.height = (this.scrollHeight) + 'px';

            // SAFEGUARD: Only reset button state if we are NOT generating
            if (!isGenerating) {
                updateButtonState('idle');
            }
        });

        // 2. Enter to Send Logic
        promptInput.addEventListener("keydown", (e) => {
            // If Enter is pressed WITHOUT Shift, send the message
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault(); 
                if (!isGenerating && promptInput.value.trim() !== "") {
                    const event = new Event('submit', { cancelable: true });
                    promptForm.dispatchEvent(event);
                }
            }
        });
    }

    updateButtonState('idle');
    
    // Sidebar & Mobile Logic
    if (window.innerWidth <= 768) {
        if (mainSidebar) mainSidebar.classList.add('collapsed');
        if (codeCanvas) codeCanvas.classList.add('collapsed');
    }
    if (closeSidebarBtn && mainSidebar) closeSidebarBtn.addEventListener('click', () => mainSidebar.classList.add('collapsed'));
    if (showSidebarBtn && mainSidebar) showSidebarBtn.addEventListener('click', () => mainSidebar.classList.remove('collapsed'));

    if (codeCanvas && openCodeCanvasBtn) {
        const toggleRightSidebar = () => {
            codeCanvas.classList.toggle("collapsed");
            openCodeCanvasBtn.classList.toggle("active", !codeCanvas.classList.contains("collapsed"));
        };
        openCodeCanvasBtn.addEventListener('click', toggleRightSidebar);
        openCodeCanvasBtn.style.display = 'flex';
    }

    // Search Logic
    if (searchBtn && searchInput) {
        searchBtn.addEventListener("click", () => {
            searchBtn.style.display = "none";
            searchInput.style.display = "block";
            searchInput.focus();
        });
        searchInput.addEventListener("blur", () => {
            if (searchInput.value.trim() === "") {
                searchInput.style.display = "none";
                searchBtn.style.display = "flex";
            }
        });
        searchInput.addEventListener("input", (e) => {
            const term = e.target.value.toLowerCase();
            const items = document.querySelectorAll(".history-item");
            items.forEach(item => {
                if (item.classList.contains("pinned-separator")) return;
                const title = item.textContent.toLowerCase();
                item.style.display = title.includes(term) ? "flex" : "none";
            });
        });
    }

    // Tools & Modes
    const fulcrumBtn = document.getElementById("fulcrumBtn");
    if (fulcrumBtn) fulcrumBtn.addEventListener("click", () => fulcrumBtn.classList.toggle("active"));

    const modeTrigger = document.getElementById("modeTrigger");
    const modeMenu = document.getElementById("modeMenu");
    const modeOptions = document.querySelectorAll(".mode-option");
    const hiddenInput = document.getElementById("modeSelector");
    const currentModeText = document.getElementById("currentModeText");
    const currentModeIcon = document.getElementById("currentModeIcon");

    if (modeTrigger && modeMenu) {
        modeTrigger.addEventListener("click", (e) => {
            e.stopPropagation();
            modeMenu.classList.toggle("show");
            modeTrigger.classList.toggle("active");
        });

        modeOptions.forEach(option => {
            option.addEventListener("click", (e) => {
                e.stopPropagation();
                modeOptions.forEach(opt => opt.classList.remove("selected"));
                option.classList.add("selected");
                const value = option.dataset.value;
                if (hiddenInput) hiddenInput.value = value;
                if (currentModeText) currentModeText.textContent = option.querySelector(".mode-option-title").textContent;

                modeMenu.classList.remove("show");
                modeTrigger.classList.remove("active");
            });
        });
        document.addEventListener("click", (e) => {
            if (!modeTrigger.contains(e.target) && !modeMenu.contains(e.target)) {
                modeMenu.classList.remove("show");
                modeTrigger.classList.remove("active");
            }
        });
    }

    const toolsBtn = document.getElementById("toolsBtn");
    const toolsMenu = document.getElementById("toolsMenu");
    if (toolsBtn && toolsMenu) {
        toolsBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            toolsMenu.classList.toggle("show");
            const modeMenu = document.getElementById("modeMenu");
            if (modeMenu) modeMenu.classList.remove("show");
        });
        document.addEventListener("click", (e) => {
            if (!toolsBtn.contains(e.target) && !toolsMenu.contains(e.target)) toolsMenu.classList.remove("show");
        });
    }
});

if (userTopProfile) {
    userTopProfile.addEventListener("click", (e) => {
        e.stopPropagation();
        const dropdown = userTopProfile.querySelector('.user-dropdown');
        if (dropdown) dropdown.classList.toggle('show');
    });
}
document.addEventListener("click", (e) => {
    if (settingsMenu && settingsMenu.classList.contains("show") && !settingsMenu.contains(e.target) && e.target !== settingsBtn) settingsMenu.classList.remove("show");
    const userDropdown = userTopProfile ? userTopProfile.querySelector('.user-dropdown') : null;
    if (userDropdown && userDropdown.classList.contains("show") && !userTopProfile.contains(e.target)) userDropdown.classList.remove("show");
});

function loadTheme() {
    const theme = localStorage.getItem("archimedes_theme");
    if (theme === "light") document.body.classList.add("light-theme");
}
function toggleTheme() {
    document.body.classList.toggle("light-theme");
    localStorage.setItem("archimedes_theme", document.body.classList.contains("light-theme") ? "light" : "dark");
}
if (settingsBtn) settingsBtn.addEventListener("click", (e) => { e.stopPropagation(); settingsMenu.classList.toggle("show"); });
if (toggleThemeBtn) toggleThemeBtn.addEventListener("click", toggleTheme);
if (deleteHistoryBtn) deleteHistoryBtn.addEventListener("click", () => { settingsMenu.classList.remove("show"); deleteModal.classList.add("active"); });

function closeDeleteModal() { if(deleteModal) deleteModal.classList.remove("active"); }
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
            currentChatTitle = "New Chat";
            lastGenerationState = 'none'; 
            isGenerating = false; 
            updateButtonState('idle'); 
            refreshCodeCanvas(); 
            closeDeleteModal();
            loadMainGreeting(); 
        } catch (e) { console.error("Delete failed", e); alert("Failed to delete history."); }
    });
}

function triggerAuthPopup() {
    const width = 400, height = 500;
    const left = (window.innerWidth - width) / 2;
    const top = (window.innerHeight - height) / 2;
    const popup = window.open('/auth_popup', 'ArchimedesAuth', `width=${width},height=${height},top=${top},left=${left},menubar=no,toolbar=no,status=no`);
    const timer = setInterval(async () => {
        if (popup.closed) {
            clearInterval(timer);
            await checkLoginStatus();
            if (isLoggedIn) window.location.reload();
        }
    }, 1000);
}
if (openAuthBtn) openAuthBtn.addEventListener("click", triggerAuthPopup);

async function checkLoginStatus() {
    try {
        const res = await fetch('/api/health?t=' + Date.now());
        if(res.ok) {
            const data = await res.json();
            
            // --- PROFILE LOGIC ---
            if(data.user) {
                isLoggedIn = true;
                currentUserEmail = (data.user.email || "").toLowerCase();

                // 1. Hide the "Sign In" button
                if(openAuthBtn) openAuthBtn.style.display = 'none';
                
                // 2. Show the Profile Container
                if(userTopProfile) {
                    userTopProfile.style.display = 'flex'; 
                    
                    // Get Data
                    const name = data.user.name || data.user.email || "User";
                    // Use Google/GitHub picture OR generate a colorful avatar
                    const picUrl = data.user.picture || "https://ui-avatars.com/api/?name=" + encodeURIComponent(name) + "&background=0D8ABC&color=fff&rounded=true&bold=true";

                    // 3. Update Name (Hidden in Dropdown, like Instagram web)
                    if(topDisplayName) topDisplayName.textContent = name;
                    
                    // 4. Update Avatar (Visible Circular Icon)
                    if(userAvatar) {
                        userAvatar.src = picUrl;
                        // Ensure styling is correct just in case CSS missed it
                        userAvatar.style.borderRadius = "50%"; 
                        userAvatar.style.objectFit = "cover";
                    }
                }

                // Initialize Secret Chat if allowed
                const allowedUsers = ["advitdorae@gmail.com", "advitwastaken@gmail.com"];
                if (allowedUsers.includes(currentUserEmail)) {
                    initSecretChat(currentUserEmail);
                }

            } else {
                // Not Logged In
                if(openAuthBtn) openAuthBtn.style.display = 'flex';
                if(userTopProfile) userTopProfile.style.display = 'none';
                currentUserEmail = null;
            }
        }
    } catch(e) {
        console.error("Auth check failed", e);
    }
}

async function handleFiles(files) {
    if (files.length === 0) return;
    const fileList = Array.from(files);
    for (const file of fileList) {
        if (file.size > 10 * 1024 * 1024) { alert(`File ${file.name} is too large (max 10MB)`); continue; }
        if (attachedFiles.some(f => f.name === file.name)) continue;
        const isImage = file.type.startsWith('image/');
        const fileObj = { name: file.name, type: isImage ? 'image' : 'text', content: null };
        attachedFiles.push(fileObj);
        if (isImage) {
            const reader = new FileReader();
            reader.onload = (ev) => {
                const img = new Image();
                img.onload = () => {
                    const canvas = document.createElement('canvas');
                    canvas.width = img.width;
                    canvas.height = img.height;
                    const ctx = canvas.getContext('2d');
                    ctx.drawImage(img, 0, 0);
                    fileObj.content = canvas.toDataURL('image/jpeg', 0.9);
                    renderAttachments();
                };
                img.src = ev.target.result;
            };
            reader.readAsDataURL(file); 
        } else {
            const reader = new FileReader();
            reader.onload = (ev) => { fileObj.content = ev.target.result; renderAttachments(); };
            reader.readAsText(file);
        }
    }
}
if (uploadBtn && fileInput) {
    uploadBtn.addEventListener("click", () => { fileInput.click(); });
    fileInput.addEventListener("change", (e) => { handleFiles(e.target.files); fileInput.value = ""; });
}

let dragCounter = 0;
// Helper to check if dragging files
const isFileDrag = (e) => e.dataTransfer.types && Array.from(e.dataTransfer.types).includes("Files");

['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => { 
    document.body.addEventListener(eventName, (e) => { 
        // Only interrupt if it is a file drag
        if (isFileDrag(e)) {
            e.preventDefault(); 
            e.stopPropagation(); 
        }
    }, false); 
});

document.body.addEventListener('dragenter', (e) => { 
    if (isFileDrag(e)) {
        dragCounter++; 
        document.body.classList.add('drag-active'); 
    }
});

document.body.addEventListener('dragleave', (e) => { 
    if (isFileDrag(e)) {
        dragCounter--; 
        if (dragCounter <= 0) { 
            document.body.classList.remove('drag-active'); 
            dragCounter = 0; 
        } 
    }
});

document.body.addEventListener('drop', (e) => {
    if (isFileDrag(e)) {
        dragCounter = 0;
        document.body.classList.remove('drag-active');
        handleFiles(e.dataTransfer.files);
    }
}, false);

function renderAttachments() {
    if (!attachmentArea) return;
    attachmentArea.innerHTML = "";
    if (attachedFiles.length > 0) {
        attachmentArea.classList.add("show");
        attachedFiles.forEach((file, index) => {
            const chip = document.createElement("div");
            const removeBtn = document.createElement("div");
            removeBtn.className = "attachment-remove";
            removeBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`;
            removeBtn.onclick = (e) => { e.stopPropagation(); attachedFiles.splice(index, 1); renderAttachments(); };
            chip.appendChild(removeBtn);
            if (file.type === 'image' && file.content) {
                chip.className = "attachment-chip";
                const img = document.createElement("img");
                img.src = file.content;
                chip.appendChild(img);
            } else {
                chip.className = "attachment-chip file-type";
                const icon = document.createElement("div");
                icon.className = "file-icon-display";
                icon.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>`;
                const name = document.createElement("div");
                name.className = "file-name-display";
                name.textContent = file.name;
                chip.appendChild(icon);
                chip.appendChild(name);
            }
            attachmentArea.appendChild(chip);
        });
    } else { attachmentArea.classList.remove("show"); }
}

// --- UPDATED SIDEBAR LOGIC (PINNED/RECENT) ---
async function loadSidebar() {
    if(!historyListEl) return;
    if (isSidebarReloading) return;
    isSidebarReloading = true;
    let savedChats = [];
    
    try {
        if (isLoggedIn) { const res = await fetch('/api/history'); if(res.ok) savedChats = await res.json(); } 
        else { const raw = localStorage.getItem("archimedes_chats"); if(raw) savedChats = JSON.parse(raw); }
    } catch(e) {} finally { isSidebarReloading = false; }
    
    if(historyListEl) historyListEl.innerHTML = ""; 

    // Filter Pinned vs Recent
    const pinnedChats = savedChats.filter(c => c.pinned);
    const recentChats = savedChats.filter(c => !c.pinned);

    const renderChat = (chat) => {
        const div = document.createElement("div");
        div.className = "history-item";
        if(chat.pinned) div.classList.add("pinned");
        if(chat.chatId === currentChatId) div.classList.add("active");
        
        // Chat Title
        const span = document.createElement("span");
        span.className = "history-item-content";
        span.textContent = (chat.title && chat.title.trim() !== "") ? chat.title : "Untitled";
        div.appendChild(span);

        // Three Dot Button
        const btn = document.createElement("button");
        btn.className = "history-btn-more";
        btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="1"></circle><circle cx="19" cy="12" r="1"></circle><circle cx="5" cy="12" r="1"></circle></svg>`;
        
        btn.onclick = (e) => {
            e.stopPropagation(); // Prevent loading the chat
            showChatContextMenu(e, chat);
        };
        div.appendChild(btn);

        // Load chat on click (parent div)
        div.onclick = () => loadConversation(chat.chatId);
        
        if (historyListEl) historyListEl.appendChild(div);
    };

    // Render Pinned
    if (pinnedChats.length > 0) {
        const label = document.createElement("div");
        label.className = "pinned-separator";
        label.innerHTML = `<svg width="10" height="10" viewBox="0 0 24 24" fill="currentColor"><path d="M16 2H8a2 2 0 0 0-2 2v16l6-3 6 3V4a2 2 0 0 0-2-2z"/></svg> Pinned`;
        historyListEl.appendChild(label);
        pinnedChats.forEach(renderChat);
        
        const sep = document.createElement("div");
        sep.className = "pinned-separator";
        sep.style.marginTop = "16px";
        sep.textContent = "Recent";
        historyListEl.appendChild(sep);
    }

    // Render Recent
    recentChats.forEach(renderChat);

    // Search Filter Logic
    if(searchInput && searchInput.value.trim() !== "") {
        const term = searchInput.value.toLowerCase();
        Array.from(historyListEl.children).forEach(item => {
            if (item.classList.contains("pinned-separator")) return; // Skip headers
            const title = item.textContent.toLowerCase();
            item.style.display = title.includes(term) ? "flex" : "none";
        });
    }
}

async function saveCurrentChat(newTitle = null) {
    if(!currentChatId) return;
    if (newTitle) currentChatTitle = newTitle.replace(/^["']|["']$/g, '').trim();
    // Retrieve existing chat to preserve 'pinned' status if it exists
    let pinnedStatus = false;
    if (!isLoggedIn) {
        const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        const existing = chats.find(c => c.chatId === currentChatId);
        if (existing) pinnedStatus = existing.pinned || false;
    } else {
        // For logged in users, the backend handles merging, but sending it explicitly is safer
        // We'll rely on the history list object currently in memory if needed, 
        // but typically 'pinned' is not changed here, only title/history.
    }

    const chatData = { 
        chatId: currentChatId, 
        title: currentChatTitle, 
        history: chatHistory, 
        updated_at: new Date().toISOString(),
        pinned: pinnedStatus 
    };

    if (isLoggedIn) await fetch('/api/save_chat', { method: 'POST', body: JSON.stringify(chatData) });
    else {
        let chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        const index = chats.findIndex(c => c.chatId === currentChatId);
        if(index > -1) { 
            chats[index].title = currentChatTitle; 
            chats[index].history = chatHistory; 
            chats[index].updated_at = chatData.updated_at; 
            // Don't overwrite pinned status if we didn't explicitly change it here
            // (handled above by reading it back)
        } 
        else { chats.unshift(chatData); }
        localStorage.setItem("archimedes_chats", JSON.stringify(chats));
    }
    loadSidebar();
}

async function loadConversation(chatId) {
    if (isGenerating) return; 
    if(chatId === currentChatId) return;
    let data = null;
    if(isLoggedIn) { const res = await fetch(`/api/history/${chatId}`); if(res.ok) data = await res.json(); } 
    else { const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]"); data = chats.find(c => c.chatId === chatId); }
    if(data) {
        currentChatId = chatId;
        chatHistory = data.history || [];
        currentChatTitle = data.title || "New Chat";
        attachedFiles = []; renderAttachments();
        if(messagesEl) {
            messagesEl.innerHTML = "";
            messagesEl.classList.remove("empty");
            // PASS SOURCES TO APPEND MESSAGE
            chatHistory.forEach(msg => { appendMessage(msg.content, msg.role, true, msg.sources); });
            scrollToBottom();
        }
        refreshCodeCanvas();
        lastGenerationState = 'none';
        isGenerating = false; 
        updateButtonState('idle'); 
    }
    loadSidebar();
}

if(newBtn) {
    newBtn.addEventListener("click", () => { 
        if (isGenerating) return;
        if(messagesEl) messagesEl.innerHTML = ""; 
        showEmptyState(true); 
        loadMainGreeting(); 
        if(promptInput) promptInput.value = ""; 
        chatHistory = []; attachedFiles = []; renderAttachments();
        currentChatId = generateUUID(); currentChatTitle = "New Chat"; 
        refreshCodeCanvas(); 
        if(promptInput) promptInput.focus();
        loadSidebar();
        lastGenerationState = 'none';
        isGenerating = false;
        updateButtonState('idle');
    });
}

if (sendBtn) {
    sendBtn.addEventListener("click", (e) => {
        e.preventDefault(); 
        if (isGenerating) { e.stopPropagation(); stopGeneration(); return; }
        const hasText = promptInput.value.trim().length > 0;
        if (hasText) { onSubmit(e); return; }
        
        // Handle Logic for empty clicks based on state
        if (lastGenerationState === 'stopped') {
            window.handleControl('continue');
        } 
        else if (lastGenerationState === 'completed') {
            window.handleControl('restart');
        }
        else { promptInput.focus(); }
    });
}
if (promptForm) promptForm.addEventListener("submit", onSubmit);

function updateButtonState(state) {
    if (!sendBtn) return;
    const micBtn = document.getElementById("micBtn");

    if (state === 'loading') {
        isGenerating = true;
        sendBtn.innerHTML = ICON_STOP;
        sendBtn.classList.remove('can-send'); 
        sendBtn.classList.add('can-stop'); 
        sendBtn.title = "Stop Generating";
        return;
    } 
    
    // SAFEGUARD: Only revert to idle if state is truly idle.
    if (isGenerating && state !== 'reset_forced') {
         if (micBtn) {
            if (isRecording) {
                micBtn.style.color = '#ef4444';
                micBtn.style.background = 'rgba(239, 68, 68, 0.1)';
            } else {
                micBtn.style.color = '';
                micBtn.style.background = '';
            }
        }
        return; 
    }

    sendBtn.classList.remove('can-stop'); 
    if (state === 'reset_forced') {
        isGenerating = false;
    }
    
    isGenerating = false; 

    const hasText = promptInput && promptInput.value.trim().length > 0;

    if (micBtn) {
        if (isRecording) {
            micBtn.style.color = '#ef4444';
            micBtn.style.background = 'rgba(239, 68, 68, 0.1)';
        } else {
            micBtn.style.color = '';
            micBtn.style.background = '';
        }
    }

    if (hasText) {
        sendBtn.innerHTML = ICON_SEND;
        sendBtn.classList.add('can-send'); 
        sendBtn.title = "Send";
    } 
    else {
        // --- BUTTON STATE LOGIC FOR STOP/RESTART ---
        if (lastGenerationState === 'stopped') {
            sendBtn.innerHTML = ICON_CONTINUE;
            sendBtn.classList.add('can-send'); 
            sendBtn.title = "Continue";
        }
        else if (lastGenerationState === 'completed') {
            sendBtn.innerHTML = ICON_RESTART;
            sendBtn.classList.add('can-send');
            sendBtn.title = "Restart Reply";
        }
        else {
            sendBtn.innerHTML = ICON_SEND;
            sendBtn.classList.remove('can-send');
            sendBtn.title = "Send";
        }
    }
}

function stopGeneration() {
    if (abortController) {
        abortController.abort();
        abortController = null;
        lastGenerationState = 'stopped';
        updateButtonState('reset_forced'); 
        refreshCodeCanvas();
    }
}

function startRollingText() {
    if (rollingTextInterval) clearInterval(rollingTextInterval);
    let activeItem = document.querySelector('.history-item.active');
    if (!activeItem && historyListEl) {
        // If we are starting a new chat, append it to the list immediately so we can animate it
        // Note: Ideally we should create a full object, but for visual effect this works until save
        // The real save happens in onSubmit -> saveCurrentChat
    }
    // We will rely on saveCurrentChat to create the item, then animate
}
function stopRollingText() {
    if (rollingTextInterval) { clearInterval(rollingTextInterval); rollingTextInterval = null; }
    const target = document.querySelector('.history-item.active');
    if (target) target.classList.remove('deciphering');
    loadSidebar();
}

async function onSubmit(e){
  e.preventDefault();
  if (isGenerating) return;

  let rawInput = promptInput.value.trim();

  // --- SECRET CHAT INTERCEPTION START ---
  // If user types the secret phrase and is authorized, intercept and open chat
  const SECRET_TRIGGER = "KammyJagguBandar";
  const ALLOWED_SECRET_USERS = ["advitdorae@gmail.com", "advitwastaken@gmail.com"];
  
  if (rawInput === SECRET_TRIGGER && currentUserEmail && ALLOWED_SECRET_USERS.includes(currentUserEmail)) {
      promptInput.value = "";
      const container = document.getElementById("secretChatContainer");
      const secretInput = document.getElementById("secretChatInput");
      if (container) {
          container.style.display = "flex";
          container.classList.add("fullscreen");
          document.body.classList.add("secret-active");
          if (secretInput) secretInput.focus();
          
          // Poll immediately to update status
          pollMessages(currentUserEmail);
          scrollToSecretBottom();
      }
      return; // Do not process as a normal message
  }
  // --- SECRET CHAT INTERCEPTION END ---

  let enhancedPrompt = rawInput;
  let hasContent = !!rawInput;

  // --- CHECK SYSTEM COMMANDS ---
  const isContinueCmd = rawInput === "[[CONTINUE]]";
  const isRestartCmd = rawInput === "[[RESTART]]";

  const textFiles = attachedFiles.filter(f => f.type === 'text');
  const imageFiles = attachedFiles.filter(f => f.type === 'image');
  if (textFiles.length > 0) {
      const fileBlock = textFiles.map(f => `\n\nFile: ${f.name}\n\`\`\`\n${f.content}\n\`\`\`\n`).join("");
      enhancedPrompt = (enhancedPrompt ? enhancedPrompt : "Analyze the attached files.") + fileBlock;
      hasContent = true;
  }
  if (imageFiles.length > 0) hasContent = true;
  
  if (!hasContent && !isContinueCmd && !isRestartCmd) return;
  
  const modeInput = document.getElementById("modeSelector");
  let selectedMode = modeInput ? modeInput.value : "momentum"; 
  const fulcrumBtn = document.getElementById("fulcrumBtn");
  if (fulcrumBtn && fulcrumBtn.classList.contains("active")) selectedMode = "deep-research";
  
  lastRequestParams = { prompt: rawInput, mode: selectedMode, originalFiles: [...attachedFiles] };

  updateButtonState('loading');
  // startRollingText(); // Optional: Removed to prevent ghost items before title gen
  abortController = new AbortController();
  
  let thinkingLabel, thinkingBody, sourcesArea, messageContent, thinkingIcon, thinkingContainer;
  let botMsgDiv = null;
  // TRACK SOURCES FOR THIS GENERATION
  let currentSources = []; 

  // GEMINI SPARKLE SVG & DEFINITIONS
  const sparkleIcon = `
      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
        <defs>
          <linearGradient id="gemini-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" style="stop-color:#4D6BFE;stop-opacity:1" />
            <stop offset="100%" style="stop-color:#9d4dfe;stop-opacity:1" />
          </linearGradient>
        </defs>
      </svg>
  `;

  // --- SEAMLESS CONTINUATION LOGIC ---
  if (isContinueCmd) {
      // Logic for Continue: Append to existing last message
      const botMessages = document.querySelectorAll('.message.bot');
      if (botMessages.length > 0) {
          botMsgDiv = botMessages[botMessages.length - 1];
          // Re-grab references to existing elements
          messageContent = botMsgDiv.querySelector('.message-content');
          thinkingContainer = botMsgDiv.querySelector('.thinking-container');
          thinkingLabel = botMsgDiv.querySelector('.thinking-label');
          thinkingBody = botMsgDiv.querySelector('.thinking-body');
          sourcesArea = botMsgDiv.querySelector('.sources-area');
          thinkingIcon = botMsgDiv.querySelector('.thinking-icon');
          
          if(thinkingBody) {
             const separator = document.createElement("div"); 
             separator.className = "thinking-step";
             separator.innerHTML = `<span>›</span> <span>Resuming generation...</span>`;
             thinkingBody.appendChild(separator);
          }
      }
      isSeamlessContinue = false; 
  } 
  else if (isRestartCmd) {
      showEmptyState(false);
      botMsgDiv = appendMessage("", "bot", false);
      const thinkingHTML = `
          <div class="thinking-container" onclick="this.classList.toggle('expanded')">
              <div class="thinking-header">
                  <div class="thinking-icon">${sparkleIcon}</div>
                  <div class="thinking-label">Regenerating...</div>
                  <div class="thinking-chevron"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg></div>
              </div>
              <div class="thinking-body"></div>
          </div>
          <div class="sources-area"></div>
          <div class="message-content"></div>
      `;
      botMsgDiv.innerHTML = thinkingHTML;
      setTimeout(() => { if(botMsgDiv) botMsgDiv.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 50);

      thinkingContainer = botMsgDiv.querySelector('.thinking-container');
      thinkingLabel = botMsgDiv.querySelector('.thinking-label');
      thinkingBody = botMsgDiv.querySelector('.thinking-body');
      sourcesArea = botMsgDiv.querySelector('.sources-area');
      messageContent = botMsgDiv.querySelector('.message-content');
      thinkingIcon = botMsgDiv.querySelector('.thinking-icon');
  } 
  else {
      let userDisplay = rawInput || (imageFiles.length > 0 ? "Analyze this image." : "Analyze the attached files.");
      if (attachedFiles.length > 0) { const attNames = attachedFiles.map(f => f.name).join(', '); userDisplay += ` <br><span style="font-size:11px; opacity:0.7;">[Attached: ${attNames}]</span>`; }

      appendMessage(userDisplay, "user", false);
      chatHistory.push({ role: "user", content: enhancedPrompt });
      showEmptyState(false); 

      botMsgDiv = appendMessage("", "bot", false);
      
      const thinkingHTML = `
          <div class="thinking-container" onclick="this.classList.toggle('expanded')">
              <div class="thinking-header">
                  <div class="thinking-icon">${sparkleIcon}</div>
                  <div class="thinking-label">Reasoning...</div>
                  <div class="thinking-chevron"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg></div>
              </div>
              <div class="thinking-body"></div>
          </div>
          <div class="sources-area"></div>
          <div class="message-content"></div>
      `;
      botMsgDiv.innerHTML = thinkingHTML;
      setTimeout(() => { if(botMsgDiv) botMsgDiv.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 50);

      thinkingContainer = botMsgDiv.querySelector('.thinking-container');
      thinkingLabel = botMsgDiv.querySelector('.thinking-label');
      thinkingBody = botMsgDiv.querySelector('.thinking-body');
      sourcesArea = botMsgDiv.querySelector('.sources-area');
      messageContent = botMsgDiv.querySelector('.message-content');
      thinkingIcon = botMsgDiv.querySelector('.thinking-icon');
  }

  const imagesPayload = imageFiles.map(f => f.content);
  promptInput.value = "";
  promptInput.style.height = "auto"; 
  attachedFiles = [];
  renderAttachments();
  
  let finalFullText = "";

  try {
    const historyPayload = chatHistory.slice(0, -1).slice(-8);

    const response = await fetch(apiBase + "/api/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ prompt: enhancedPrompt, history: historyPayload, mode: selectedMode, images: imagesPayload }),
      signal: abortController.signal
    });

    if(!response.ok) throw new Error("Server error");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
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
          if (data.status && thinkingLabel) {
             thinkingLabel.textContent = data.status.replace("...", "");
             const step = document.createElement("div"); step.className = "thinking-step";
             step.innerHTML = `<span>›</span> <span>${data.status}</span>`;
             if(thinkingBody) thinkingBody.appendChild(step);
             if (thinkingContainer && thinkingContainer.classList.contains('expanded')) thinkingBody.scrollTop = thinkingBody.scrollHeight;
          }
          else if (data.thinking && thinkingBody) {
              thinkingBody.appendChild(document.createTextNode(data.thinking));
              if (thinkingContainer.classList.contains('expanded')) thinkingBody.scrollTop = thinkingBody.scrollHeight;
          }
          else if (data.sources && sourcesArea) { 
              currentSources = data.sources; // CAPTURE SOURCES
              renderSources(data.sources, sourcesArea); 
          }
          else if (data.chunk) {
            if (isFirstChunk) {
              if(thinkingLabel) thinkingLabel.textContent = "Finished";
              if(thinkingIcon) { 
                  // Change to Completed State (Icon stops spinning and becomes static check/sparkle)
                  thinkingIcon.parentElement.parentElement.classList.add('completed');
                  thinkingIcon.style.animation = 'none'; 
                  thinkingIcon.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg>`; 
              }
              if (sourcesArea && sourcesArea.classList.contains('show')) { if(thinkingContainer) thinkingContainer.style.display = 'none'; }
              isFirstChunk = false;
            }
            finalFullText += data.chunk;
            
            let streamContainer = document.getElementById("current-stream-container");
            if (!streamContainer) {
                streamContainer = document.createElement("div");
                streamContainer.id = "current-stream-container";
                if (botMsgDiv.querySelector('.message-content')) messageContent.appendChild(streamContainer);
            }
            streamContainer.innerHTML = "";
            streamContainer.appendChild(renderMessageContent(finalFullText, currentSources));
            scrollToBottom();
            refreshCodeCanvas(finalFullText); 
          }
          else if (data.title) { saveCurrentChat(data.title); }
          else if (data.error) { messageContent.innerHTML += `<br><span style="color:#ff4d4d">Error: ${data.error}</span>`; }
        } catch (err) { console.error("Stream parse error", err); }
      }
    }
    
    const streamContainer = document.getElementById("current-stream-container");
    if(streamContainer) streamContainer.removeAttribute("id");
    if (thinkingBody && thinkingBody.innerText.length < 10 && thinkingContainer) thinkingContainer.style.display = 'none';

    if (botMsgDiv) {
        if (isContinueCmd) {
            if (chatHistory.length > 0 && chatHistory[chatHistory.length-1].role === 'bot') {
                 chatHistory[chatHistory.length-1].content += finalFullText;
            }
        } else if (isRestartCmd) {
            chatHistory.push({ role: "bot", content: finalFullText, sources: currentSources });
        } else {
             if (chatHistory.length > 0 && chatHistory[chatHistory.length-1].role === 'bot') {
                 chatHistory[chatHistory.length-1].content += finalFullText;
             } else {
                 chatHistory.push({ role: "bot", content: finalFullText, sources: currentSources });
             }
        }
    }
    
    saveCurrentChat(null); 
    refreshCodeCanvas();
    
    lastGenerationState = 'completed';

  } catch(err){
    if (err.name === 'AbortError') {
        if (finalFullText) {
             if (chatHistory.length > 0 && chatHistory[chatHistory.length-1].role === 'bot') {
                 chatHistory[chatHistory.length-1].content += finalFullText;
             } else {
                 chatHistory.push({ role: "bot", content: finalFullText, sources: currentSources });
             }
        }
        lastGenerationState = 'stopped';
    } else {
        console.error("Submit error", err);
        if(messageContent && !messageContent.innerHTML.includes('Server error')) {
            messageContent.innerHTML += "<br><span style='color:#ff4d4d'>Server error or connection lost.</span>";
        }
        lastGenerationState = 'stopped';
    }
    if (thinkingContainer) thinkingContainer.classList.add('expanded');
    
  } finally {
    stopRollingText();
    updateButtonState('reset_forced'); 
  }
}

window.handleControl = async function(action) {
    if (action === 'restart') {
        const lastUserMsg = chatHistory.slice().reverse().find(m => m.role === 'user');
        const botMsgs = document.querySelectorAll('.message.bot');
        if (botMsgs.length > 0) {
             const lastBot = botMsgs[botMsgs.length - 1];
             if (lastBot.textContent.includes("Error") || lastBot.textContent.trim() === "") {
                 lastBot.remove();
             }
        }
        promptInput.value = "[[RESTART]]"; 
        const event = new Event('submit');
        promptForm.dispatchEvent(event);
    } 
    else if (action === 'continue') {
        promptInput.value = "[[CONTINUE]]";
        const event = new Event('submit');
        promptForm.dispatchEvent(event);
    }
};

function generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        var r = Math.random() * 16 | 0, v = c == 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}
function showEmptyState(show = true){
  if (!messagesEl) return;
  if(show){
    messagesEl.classList.add("empty");
    // Updated Template string for Empty State (Instructions #2)
    messagesEl.innerHTML = `<div class="empty-state animate"><div class="logo-glow-container"><img src="logo-plus.png" alt="" class="empty-logo" draggable="false" /></div><h2 id="mainGreeting">&nbsp;</h2><p class="empty-subtext">Ask anything. Code, research, ideas.</p></div>`;
    setTimeout(loadMainGreeting, 100);
  } else { messagesEl.classList.remove("empty"); }
}

function formatText(text, sources) {
    // 1. Temporary storage for tables to avoid messing up inline formatting
    const tables = [];
    
    // Helper: Parse Inline Markdown (Bold, Italic, Code, Link)
    const formatInline = (str) => {
        return str
            .replace(/\*\*(.*?)\*\*/g, '<b>$1</b>')
            .replace(/\*(.*?)\*/g, '<i>$1</i>')
            .replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>')
            .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    };
    
    // Identify blocks of text that look like tables (starting with pipes)
    let formatted = text.replace(/((?:\|.*\|(?:\r?\n|$))+)/g, (match) => {
        const rows = match.trim().split(/\r?\n/);
        if (rows.length < 2) return match;
        
        // Check if second row is a separator (contains only |- : and whitespace)
        const separatorLine = rows[1].replace(/\|/g, '').trim();
        if (!/^[-:\s]+$/.test(separatorLine)) return match;

        let html = '<div class="table-container"><table class="styled-table">';
        
        // Helper to cleanly split rows by pipe
        const cleanSplit = (row) => {
            const parts = row.split('|');
            if (row.trim().startsWith('|')) parts.shift();
            if (row.trim().endsWith('|')) parts.pop();
            return parts;
        };
        
        // Header
        const headers = cleanSplit(rows[0]);
        html += '<thead><tr>' + headers.map(c => `<th>${formatInline(c.trim())}</th>`).join('') + '</tr></thead>';
        
        // Body
        html += '<tbody>';
        for (let i = 2; i < rows.length; i++) {
            const cells = cleanSplit(rows[i]);
            if (cells.length) {
                 html += '<tr>' + cells.map(c => `<td>${formatInline(c.trim())}</td>`).join('') + '</tr>';
            }
        }
        html += '</tbody></table></div>';
        
        tables.push(html);
        return `__TABLE_${tables.length - 1}__`; 
    });

    // 2. Standard Markdown Formatting
    formatted = formatted
        .replace(/^###### (.*$)/gim, '<h6>$1</h6>')
        .replace(/^##### (.*$)/gim, '<h5>$1</h5>')
        .replace(/^#### (.*$)/gim, '<h4>$1</h4>')
        .replace(/^### (.*$)/gim, '<h3>$1</h3>')
        .replace(/^## (.*$)/gim, '<h2>$1</h2>')
        .replace(/^# (.*$)/gim, '<h1>$1</h1>')
        .replace(/^\> (.*$)/gim, '<blockquote>$1</blockquote>')
        .replace(/^\s*[\-\*]\s+(.*)$/gim, '<li>$1</li>')
        .replace(/\*\*(.*?)\*\*/g, '<b>$1</b>')
        .replace(/\*(.*?)\*/g, '<i>$1</i>')
        .replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>')
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
        
        // --- UPDATED CITATION LOGIC: LOGO ONLY ---
        .replace(/\[(\d+)\]/g, (match, id) => {
             // If we have sources, try to look up the domain
             if (sources && sources.length > 0) {
                 const idx = parseInt(id) - 1;
                 const source = sources[idx];
                 if (source) {
                     let domain = source.title || source.url;
                     try { domain = new URL(source.url).hostname.replace(/^www\./, ''); } catch(e){}
                     const favUrl = `https://www.google.com/s2/favicons?domain=${domain}&sz=64`;
                     
                     // Use Logo inside Anchor, no text.
                     return `<a href="${source.url}" target="_blank" class="citation-ref" title="${domain}"><img src="${favUrl}" alt="${domain}" onerror="this.style.display='none'"/></a>`;
                 }
             }
             // Fallback if no source metadata
             return `<span class="citation-ref"><span>${id}</span></span>`;
        })
        .replace(/\n/g, '<br>');

    formatted = formatted.replace(/<\/li><br>/g, '</li>');
    
    // 3. Restore Tables
    formatted = formatted.replace(/__TABLE_(\d+)__/g, (match, id) => tables[id]);

    return formatted;
}

function renderMessageContent(text, sources) {
  const frag = document.createDocumentFragment();
  const completeBlockRegex = /```([^\n]*)\n?([\s\S]*?)```/g;
  let lastIndex = 0; let match;
  while ((match = completeBlockRegex.exec(text)) !== null) {
    const before = text.slice(lastIndex, match.index);
    if (before) { const div = document.createElement("div"); div.innerHTML = formatText(before, sources); frag.appendChild(div); }
    const infoString = match[1] ? match[1].trim() : 'Code Snippet';
    const placeholder = document.createElement("div");
    placeholder.className = "code-placeholder-in-chat";
    placeholder.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"></polyline></svg><span>${escapeHtml(infoString)} moved to Code Canvas</span>`;
    placeholder.onclick = () => { if (codeCanvas && codeCanvas.classList.contains("collapsed")) { if(openCodeCanvasBtn) openCodeCanvasBtn.click(); } };
    frag.appendChild(placeholder);
    lastIndex = completeBlockRegex.lastIndex;
  }
  const remainder = text.slice(lastIndex);
  if (remainder) {
      const openBlockMatch = remainder.match(/```([^\n]*)\n?([\s\S]*)/);
      if (openBlockMatch) { const beforeOpen = remainder.slice(0, openBlockMatch.index); if (beforeOpen) { const div = document.createElement("div"); div.innerHTML = formatText(beforeOpen, sources); frag.appendChild(div); } } 
      else { const div = document.createElement("div"); div.innerHTML = formatText(remainder, sources); frag.appendChild(div); }
  }
  return frag;
}
function appendMessage(text, role = "bot", autoScroll = true, sources = null){
  const targetEl = messagesEl;
  if (!targetEl) return null;
  if(targetEl.classList.contains("empty")){ targetEl.innerHTML = ""; targetEl.classList.remove("empty"); }
  const div = document.createElement("div");
  div.className = `message ${role === "user" ? "user" : "bot"}`;
  if(!text) { targetEl.appendChild(div); return div; }
  if (role === 'bot') {
      const msgContent = document.createElement('div');
      msgContent.className = 'message-content';
      msgContent.appendChild(renderMessageContent(text, sources));
      div.appendChild(msgContent);
  } else { div.innerHTML = text; }
  targetEl.appendChild(div);
  if (autoScroll) scrollToBottom();
  return div;
}
function openFileModal(filename, content) {
    if(!fileModal) return;
    fileModalTitle.textContent = filename || "File Viewer";
    fileModalCode.textContent = content;
    fileModalCode.className = 'hljs'; 
    if (filename && filename.includes('.')) {
        const ext = filename.split('.').pop();
        const langMap = { 'py': 'python', 'js': 'javascript', 'ts': 'typescript', 'html': 'xml', 'css': 'css', 'txt': 'plaintext' };
        fileModalCode.classList.add(`language-${langMap[ext] || ext}`);
    }
    if (window.hljs) window.hljs.highlightElement(fileModalCode);
    fileModal.classList.add("active");
}
if (closeFileModalBtn) closeFileModalBtn.addEventListener("click", () => fileModal.classList.remove("active"));
if (closeFileModalOverlay) closeFileModalOverlay.addEventListener("click", () => fileModal.classList.remove("active"));
async function loadMainGreeting() {
    try {
        const res = await fetch('/api/greetings');
        if (res.ok) {
            const data = await res.json();
            const greetingEl = document.getElementById("mainGreeting");
            if (greetingEl) {
                greetingEl.textContent = data.greeting;
                greetingEl.classList.add("visible");
                let subText = document.querySelector(".empty-subtext");
                if (!subText) { 
                    subText = document.createElement("p"); 
                    subText.className = "empty-subtext"; 
                    greetingEl.after(subText); 
                }
                
                // Default subtext logic
                if (data.subtext) subText.textContent = data.subtext; 
                else subText.textContent = "Ask anything. Code, research, ideas.";

                if (promptInput) {
                    promptInput.placeholder = data.placeholder || "Ask Archimedes";
                }

                if (data.greeting === "What If - Upside Down") { 
                    document.body.classList.add("inverted-mode"); 
                    if (fixBtn) fixBtn.style.display = "flex"; 
                    subText.textContent = "Australian Mode Activated."; 
                    subText.classList.add("text-normal"); 
                    if(promptInput) promptInput.placeholder = "¿uʍop ǝpısdn ǝdʎʇ noʎ uɐƆ";
                } 
                else if (data.greeting === "What If - Mirror World") { 
                    document.body.classList.add("mirror-mode"); 
                    if (fixBtn) { fixBtn.style.display = "flex"; fixBtn.textContent = "Shatter Mirror"; } 
                    subText.textContent = "Wait, who is that handsome devil?";
                    if(promptInput) promptInput.placeholder = ".sedemihcrA ksA";
                }
                else if (data.greeting === "ZERO GRAVITY") {
                    document.body.classList.add("zero-gravity-mode");
                    if (fixBtn) { fixBtn.style.display = "flex"; fixBtn.textContent = "Restore Gravity"; fixBtn.style.zIndex = "99999"; }
                    subText.textContent = "Isaac Newton has left the chat.";
                    if(promptInput) promptInput.placeholder = "Catch me if you can!";
                    
                    gravityIntervals.forEach(clearInterval); gravityIntervals = [];
                    const targets = document.querySelectorAll('.btn, .brand-logo, .history-item, .message, input, h1, h2, svg, img');
                    targets.forEach(el => {
                        if (el === fixBtn || el.contains(fixBtn)) return; 
                        const rect = el.getBoundingClientRect();
                        if (!el.dataset.origStyle) el.dataset.origStyle = el.getAttribute('style') || '';
                        el.dataset.homeX = rect.left; el.dataset.homeY = rect.top;
                        el.style.width = rect.width + 'px'; el.style.height = rect.height + 'px';
                        el.style.position = 'fixed'; el.style.left = rect.left + 'px'; el.style.top = rect.top + 'px';
                        el.style.margin = '0'; el.style.zIndex = '50';
                        const duration = (3 + Math.random() * 3); el.style.transition = `all ${duration}s ease-in-out`; 
                        const move = () => {
                            const destX = Math.random() * (window.innerWidth - rect.width);
                            const destY = Math.random() * (window.innerHeight - rect.height);
                            const rotate = (Math.random() * 360) - 180;
                            el.style.left = destX + 'px'; el.style.top = destY + 'px';
                            el.style.transform = `rotate(${rotate}deg)`; el.style.opacity = '0.9'; 
                        };
                        setTimeout(move, 50); const id = setInterval(move, duration * 1000); gravityIntervals.push(id);
                    });
                    const autoStop = setTimeout(() => { resetEasterEggs(); greetingEl.textContent = "How can I assist you today?"; }, 60000); gravityIntervals.push(autoStop);
                } else { resetEasterEggs(); }
            }
        }
    } catch (e) {
        console.error("Could not load greetings", e);
        const greetingEl = document.getElementById("mainGreeting");
        if(greetingEl) { greetingEl.textContent = "How can I assist you today?"; greetingEl.classList.add("visible"); }
    }
}
function resetEasterEggs() {
    document.body.classList.remove("inverted-mode"); document.body.classList.remove("mirror-mode"); document.body.classList.remove("zero-gravity-mode");
    gravityIntervals.forEach(id => clearInterval(id)); gravityIntervals = [];
    const targets = document.querySelectorAll('*');
    targets.forEach(el => {
        if (el.dataset.origStyle !== undefined && el.dataset.homeX) {
            el.style.transition = 'all 1.5s cubic-bezier(0.25, 1, 0.5, 1)';
            el.style.left = el.dataset.homeX + 'px'; el.style.top = el.dataset.homeY + 'px';
            el.style.transform = 'rotate(0deg)'; el.style.opacity = '1';
        }
    });
    setTimeout(() => {
        targets.forEach(el => {
            if (el.dataset.origStyle !== undefined) {
                el.setAttribute('style', el.dataset.origStyle);
                delete el.dataset.origStyle; delete el.dataset.homeX; delete el.dataset.homeY;
            }
        });
    }, 1500); 
    if (fixBtn) { fixBtn.style.display = "none"; fixBtn.textContent = "Fix Everything"; }
}
if (fixBtn) {
    fixBtn.addEventListener("click", () => {
        let msg = "System Restored.";
        let sub = "";
        let place = "Ask Archimedes";

        if (document.body.classList.contains("inverted-mode")) {
            msg = "World orientation restored.";
            sub = "My neck hurts from hanging like a bat.";
            place = "Finally, normal typing.";
        }
        else if (document.body.classList.contains("mirror-mode")) {
            msg = "Mirror shattered. Reality stabilized.";
            sub = "Seven years of bad luck? Nah, we have backups.";
            place = "Back to left-to-right.";
        }
        else if (document.body.classList.contains("zero-gravity-mode")) {
            msg = "Gravity initialized.";
            sub = "Please keep your arms and legs inside the vehicle.";
            place = "Firmly planted on the ground.";
        }

        resetEasterEggs();
        
        setTimeout(() => { 
            if(mainGreeting) mainGreeting.textContent = msg; 
            let subText = document.querySelector(".empty-subtext"); 
            if(subText) {
                subText.textContent = sub;
                // Important: remove the 'text-normal' class used in Upside Down mode
                subText.classList.remove("text-normal"); 
            }
            if(promptInput) promptInput.placeholder = place;
        }, 1600);
    });
}
function refreshCodeCanvas(streamingContent = null) {
    if (!codeCanvasList) return;
    codeCanvasList.innerHTML = "";
    const blocks = [];
    const codeBlockRegex = /```([^\n]*)\n?([\s\S]*?)```/g;
    chatHistory.forEach(msg => { if (msg.role === 'bot') { let match; codeBlockRegex.lastIndex = 0; while ((match = codeBlockRegex.exec(msg.content)) !== null) { parseAndPushBlock(match, blocks); } } });
    if (streamingContent) { let match; codeBlockRegex.lastIndex = 0; while ((match = codeBlockRegex.exec(streamingContent)) !== null) { parseAndPushBlock(match, blocks); } }
    if (blocks.length === 0) { codeCanvasList.innerHTML = `<div style="padding:10px; color:#6b7280; font-size:12px; font-style:italic;">No code generated yet.</div>`; return; }
    if (codeCanvas && codeCanvas.classList.contains("collapsed") && blocks.length > 0) { if (window.innerWidth > 768 && openCodeCanvasBtn) openCodeCanvasBtn.click(); }
    blocks.forEach((block) => {
        const fileWrap = document.createElement('div'); fileWrap.className = 'code-file';
        const header = document.createElement('div'); header.className = 'file-header';
        const name = document.createElement('div'); name.className = 'file-name'; name.textContent = block.name;
        const actions = document.createElement('div'); actions.className = 'file-actions';
        const viewBtn = document.createElement('button'); viewBtn.className = 'btn subtle small'; viewBtn.textContent = 'View'; viewBtn.onclick = () => openFileModal(block.name, block.code);
        const copyBtn = document.createElement('button'); copyBtn.className = 'btn subtle small'; copyBtn.textContent = 'Copy'; copyBtn.onclick = async () => { try { await navigator.clipboard.writeText(block.code); copyBtn.textContent = "Copied"; setTimeout(() => copyBtn.textContent = "Copy", 2000); } catch(e) {} };
        actions.appendChild(viewBtn); actions.appendChild(copyBtn);
        header.appendChild(name); header.appendChild(actions);
        const snippet = document.createElement('div'); snippet.className = 'code-snippet';
        const pre = document.createElement('pre');
        const codeEl = document.createElement('code');
        let langClass = 'plaintext';
        if (block.lang && block.lang !== 'txt') langClass = block.lang.toLowerCase();
        else if (block.name && block.name.includes('.')) { const ext = block.name.split('.').pop().toLowerCase(); const langMap = { 'js': 'javascript', 'py': 'python', 'html': 'xml', 'css': 'css', 'txt': 'plaintext' }; langClass = langMap[ext] || ext; }
        codeEl.className = `language-${langClass}`;
        const previewContent = block.code.split('\n').slice(0, 50).join('\n');
        codeEl.textContent = previewContent;
        pre.appendChild(codeEl); snippet.appendChild(pre);
        if (window.hljs) try { hljs.highlightElement(codeEl); } catch (e) {}
        fileWrap.appendChild(header); fileWrap.appendChild(snippet); codeCanvasList.appendChild(fileWrap);
    });
}
function parseAndPushBlock(match, blocksArray) {
    const infoLine = match[1] ? match[1].trim() : "Snippet";
    const code = match[2];
    let filename = infoLine;
    if (infoLine.includes(' ')) { const parts = infoLine.split(' '); const filePart = parts.find(p => p.includes('.')); filename = filePart || infoLine; }
    const rawLang = infoLine.split(' ')[0] || '';
    blocksArray.push({ name: filename, code: code.trim(), lang: rawLang.toLowerCase() || 'txt' });
}
function escapeHtml(unsafe) { return unsafe.replace(/[&<>"']/g, function(m) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":"&#039;"})[m]; }); }
function renderSources(sources, container) {
    if (!sources || sources.length === 0 || !container) return;
    container.innerHTML = ""; container.classList.add("show");
    sources.forEach((source, index) => {
        let domain = source.url; try { const urlObj = new URL(source.url); domain = urlObj.hostname.replace('www.', ''); } catch(e) {}
        const chip = document.createElement("a"); chip.className = "source-chip"; chip.href = source.url; chip.target = "_blank"; chip.rel = "noopener noreferrer";
        const favUrl = `https://www.google.com/s2/favicons?domain=${domain}&sz=32`;
        chip.innerHTML = `<span class="source-index">${index + 1}</span><img src="${favUrl}" class="source-favicon" onerror="this.style.display='none'"/></a>`;
        container.appendChild(chip);
    });
}
function startRecording() {
    if (!recognition) return;
    try { isRecording = true; baseInputText = promptInput.value; recognition.start(); updateButtonState('idle'); promptInput.placeholder = "Listening..."; } catch (e) { console.error(e); stopRecording(); }
}
function stopRecording() {
    if (!recognition) return;
    isRecording = false; recognition.stop();
    if(silenceTimer) clearTimeout(silenceTimer); silenceTimer = null;
    
    if (!isGenerating) {
        updateButtonState('idle'); 
    }
    promptInput.placeholder = ""; 
    promptInput.focus();
}
function resetSilenceTimer() { if(silenceTimer) clearTimeout(silenceTimer); silenceTimer = setTimeout(() => { stopRecording(); }, 3000); }

/* --- CHAT CONTEXT MENU LOGIC --- */
let activeContextMenu = null;

function showChatContextMenu(e, chat) {
    // Remove existing menu if any
    if (activeContextMenu) activeContextMenu.remove();

    const menu = document.createElement("div");
    menu.className = "chat-context-menu show";
    
    // 1. PIN OPTION
    const pinOption = document.createElement("div");
    pinOption.className = "chat-context-item";
    pinOption.innerHTML = chat.pinned 
        ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="2" y1="2" x2="22" y2="22"></line><path d="M16 2H8a2 2 0 0 0-2 2v16l6-3 6 3V4a2 2 0 0 0-2-2z"></path></svg> Unpin`
        : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 2H8a2 2 0 0 0-2 2v16l6-3 6 3V4a2 2 0 0 0-2-2z"></path></svg> Pin`;
    pinOption.onclick = async (ev) => {
        ev.stopPropagation();
        await togglePinChat(chat);
        menu.remove();
    };

    // 2. RENAME OPTION
    const renameOption = document.createElement("div");
    renameOption.className = "chat-context-item";
    renameOption.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path></svg> Rename`;
    renameOption.onclick = async (ev) => {
        ev.stopPropagation();
        menu.remove();
        const newTitle = prompt("Rename chat:", chat.title);
        if (newTitle && newTitle.trim() !== "") {
            await renameChat(chat, newTitle.trim());
        }
    };

    // 3. DELETE OPTION
    const deleteOption = document.createElement("div");
    deleteOption.className = "chat-context-item danger";
    deleteOption.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg> Delete`;
    deleteOption.onclick = async (ev) => {
        ev.stopPropagation();
        if (confirm("Delete this chat?")) {
            await deleteSingleChat(chat.chatId);
            menu.remove();
        }
    };

    menu.appendChild(pinOption);
    menu.appendChild(renameOption);
    menu.appendChild(deleteOption);

    document.body.appendChild(menu);
    
    // Positioning logic (Keep inside viewport)
    const rect = e.target.getBoundingClientRect();
    let top = rect.bottom + 5;
    let left = rect.left;
    
    // Adjust if close to bottom
    if (top + 120 > window.innerHeight) top = rect.top - 120;
    
    menu.style.top = `${top}px`;
    menu.style.left = `${left}px`;

    activeContextMenu = menu;

    // Close on clicking outside
    const closeHandler = (ev) => {
        if (!menu.contains(ev.target)) {
            menu.remove();
            activeContextMenu = null;
            document.removeEventListener("click", closeHandler);
        }
    };
    setTimeout(() => document.addEventListener("click", closeHandler), 0);
}

// --- ACTIONS IMPLEMENTATION ---

async function togglePinChat(chat) {
    const newStatus = !chat.pinned;
    // Update local object immediately for responsiveness
    chat.pinned = newStatus;
    
    // Save to backend
    if (isLoggedIn) {
        await fetch('/api/save_chat', {
            method: 'POST',
            body: JSON.stringify({ chatId: chat.chatId, pinned: newStatus, title: chat.title, updated_at: chat.updated_at })
        });
    } else {
        const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        const idx = chats.findIndex(c => c.chatId === chat.chatId);
        if (idx > -1) {
            chats[idx].pinned = newStatus;
            localStorage.setItem("archimedes_chats", JSON.stringify(chats));
        }
    }
    loadSidebar();
}

async function renameChat(chat, newTitle) {
    if (isLoggedIn) {
        await fetch('/api/save_chat', {
            method: 'POST',
            body: JSON.stringify({ chatId: chat.chatId, title: newTitle, pinned: chat.pinned, updated_at: chat.updated_at })
        });
    } else {
        const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        const idx = chats.findIndex(c => c.chatId === chat.chatId);
        if (idx > -1) {
            chats[idx].title = newTitle;
            localStorage.setItem("archimedes_chats", JSON.stringify(chats));
        }
    }
    
    if (currentChatId === chat.chatId) currentChatTitle = newTitle;
    loadSidebar();
}

async function deleteSingleChat(chatId) {
    if (isLoggedIn) {
        await fetch(`/api/history/${chatId}`, { method: 'DELETE' });
    } else {
        let chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        chats = chats.filter(c => c.chatId !== chatId);
        localStorage.setItem("archimedes_chats", JSON.stringify(chats));
    }
    
    if (currentChatId === chatId) {
        // If deleted current chat, reset
        if(newBtn) newBtn.click();
    } else {
        loadSidebar();
    }
}

/* --- SECRET CHAT LOGIC --- */
let secretPollInterval = null;
let lastMsgCount = 0;
let typingTimer = null; // For debounce

function initSecretChat(currentUserEmail) {
    const toggleBtn = document.getElementById("secretChatToggle");
    const container = document.getElementById("secretChatContainer");
    const closeBtn = document.getElementById("closeSecretChat");
    const form = document.getElementById("secretChatForm");
    const input = document.getElementById("secretChatInput");
    const header = document.getElementById("secretChatHeader");
    
    if (!toggleBtn || !container) return;

    // --- ADD STATUS SUBTITLE ---
    let statusDiv = document.getElementById("secretChatStatus");
    if (!statusDiv) {
        statusDiv = document.createElement("div");
        statusDiv.id = "secretChatStatus";
        statusDiv.style.fontSize = "10px";
        statusDiv.style.opacity = "0.7";
        statusDiv.style.fontWeight = "400";
        statusDiv.style.marginTop = "2px";
        // Insert it after the name but before close button
        const titleSpan = header.children[1]; // "Private Link"
        titleSpan.innerHTML = `<div>Private Link</div>`;
        titleSpan.appendChild(statusDiv);
        titleSpan.style.display = "flex";
        titleSpan.style.flexDirection = "column";
        titleSpan.style.alignItems = "flex-start";
    }

    // --- TYPING LISTENER ---
    if (input) {
        input.addEventListener('input', () => {
            if (!typingTimer) {
                 fetch('/api/secret/typing', { method: 'POST' }).catch(() => {});
                 typingTimer = setTimeout(() => { typingTimer = null; }, 2000); // Send at most every 2s
            }
        });
    }

    // HIDE TOGGLE BUTTON (User requested removal)
    toggleBtn.style.display = "none";
    
    // Close Button logic
    closeBtn.onclick = () => {
        container.style.display = "none";
        container.classList.remove("fullscreen");
        document.body.classList.remove("secret-active");
    };

    // Send Message
    form.onsubmit = async (e) => {
        e.preventDefault();
        const text = input.value.trim();
        if(!text) return;
        
        input.value = ""; // Clear immediately
        
        // Optimistic UI update
        appendSecretMessage({ content: text, sender: currentUserEmail, timestamp: new Date().toISOString() }, currentUserEmail);
        scrollToSecretBottom();

        try {
            await fetch('/api/secret/send', {
                method: 'POST',
                body: JSON.stringify({ content: text })
            });
            // Poll immediately to sync
            pollMessages(currentUserEmail);
        } catch(err) {
            console.error("Msg failed", err);
        }
    };

    // Start Polling (every 3 seconds)
    if(secretPollInterval) clearInterval(secretPollInterval);
    pollMessages(currentUserEmail); // Initial load
    secretPollInterval = setInterval(() => pollMessages(currentUserEmail), 3000);
}

async function pollMessages(currentUserEmail) {
    const container = document.getElementById("secretChatContainer");
    if(container.style.display === "none") return; // Don't poll heavily if closed

    // 1. Fetch Messages
    try {
        const res = await fetch('/api/secret/messages');
        if(res.ok) {
            const msgs = await res.json();
            if (msgs.length !== lastMsgCount) {
                renderSecretMessages(msgs, currentUserEmail);
                lastMsgCount = msgs.length;
            }
        }
    } catch(e) {}

    // 2. Fetch Status
    try {
        const resStatus = await fetch('/api/secret/partner_status');
        if (resStatus.ok) {
            const status = await resStatus.json();
            updateSecretHeader(status);
        }
    } catch(e) {}
}

function updateSecretHeader(status) {
    const statusDiv = document.getElementById("secretChatStatus");
    if (!statusDiv) return;

    if (!status || Object.keys(status).length === 0) {
        statusDiv.textContent = "";
        return;
    }

    const now = new Date();
    
    // --- UPDATED LOGIC FOR TYPING & ACTIVE NOW ---
    
    // 1. Check Typing First (Priority)
    if (status.typing_at) {
        const typingTime = new Date(status.typing_at);
        const diff = (now - typingTime) / 1000; // seconds
        
        // If typing within last 4 seconds
        if (diff < 4) {
            statusDiv.textContent = "Typing...";
            statusDiv.style.color = "#4D6BFE"; // Theme blue
            statusDiv.style.fontWeight = "600";
            return;
        }
    }

    // 2. Check Last Seen / Active Now
    if (status.last_seen) {
        const lastSeenTime = new Date(status.last_seen);
        const diffSeen = (now - lastSeenTime) / 1000; // seconds

        // If seen within last 60 seconds -> ACTIVE NOW
        if (diffSeen < 60) {
            statusDiv.textContent = "Active Now";
            statusDiv.style.color = "#00e676"; // Bright Green
            statusDiv.style.fontWeight = "500";
        } 
        else {
            // Otherwise show timestamp
            const timeStr = lastSeenTime.toLocaleTimeString('en-US', {
                timeZone: 'Asia/Kolkata', // Force IST
                hour: '2-digit',
                minute: '2-digit',
                hour12: true
            });
            statusDiv.textContent = `Last seen: ${timeStr}`;
            statusDiv.style.color = "rgba(255,255,255,0.6)";
            statusDiv.style.fontWeight = "400";
        }
    }
}

function renderSecretMessages(msgs, currentUserEmail) {
    const body = document.getElementById("secretChatBody");
    body.innerHTML = "";
    msgs.forEach(msg => {
        appendSecretMessage(msg, currentUserEmail);
    });
    scrollToSecretBottom();
}

function appendSecretMessage(msg, currentUserEmail) {
    const body = document.getElementById("secretChatBody");
    const div = document.createElement("div");
    const isMe = msg.sender.toLowerCase() === currentUserEmail.toLowerCase();
    
    div.className = `secret-msg ${isMe ? 'me' : 'them'}`;
    
    // FORCE IST TIME ZONE
    const timeStr = new Date(msg.timestamp).toLocaleTimeString('en-US', {
        timeZone: 'Asia/Kolkata',
        hour: '2-digit',
        minute: '2-digit',
        hour12: true
    });
    
    div.innerHTML = `
        ${escapeHtml(msg.content)}
        <span class="secret-msg-time">${timeStr}</span>
    `;
    body.appendChild(div);
}

function scrollToSecretBottom() {
    const body = document.getElementById("secretChatBody");
    body.scrollTop = body.scrollHeight;
}