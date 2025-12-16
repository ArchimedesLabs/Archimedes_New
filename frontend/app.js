/* app.js — Streaming, History, Persistence, Highlighting, File Artifacts, Settings & Theme */

const apiBase = ""; 

// DOM Elements
const messagesEl = document.getElementById("messages");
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
let isGenerating = false;
let abortController = null;
let currentMode = 'momentum'; // UPDATED DEFAULT
let attachedFiles = [];
let isSidebarReloading = false;
let gravityIntervals = []; // Store intervals to stop floating later

// --- SPEECH RECOGNITION STATE ---
let isRecording = false;
let recognition = null;
let silenceTimer = null; // Timer to track 3s silence
let baseInputText = "";  // To store text present before recording started

// --- ANCIENT MANUSCRIPT EFFECT VARIABLES ---
let rollingTextInterval = null;
const ancientChars = "αβγδεζηθικλμνξοπρστυφχψωΣΔΦΩΠΨ☤☥∞∫∂∇ᚠᚢᚦᚨᚱᚲ";

// SVG Icons - Sleek / Minimal
const ICON_SEND = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>`;
const ICON_STOP = `<svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="6" y="6" width="12" height="12" rx="2"></rect></svg>`;
const ICON_MIC = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="23"></line><line x1="8" y1="23" x2="16" y2="23"></line></svg>`;

const ICON_FILE = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>`;
const ICON_CLOSE = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`;

document.addEventListener("DOMContentLoaded", async () => {
    loadTheme(); 
    await checkLoginStatus();
    currentChatId = generateUUID();
    currentChatTitle = "New Chat"; 
    
    if (historyListEl) loadSidebar();
    
    // Load greetings on the main screen now
    loadMainGreeting();
    
    if (promptInput) promptInput.focus();

    // --- SPEECH RECOGNITION SETUP ---
    if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        recognition = new SpeechRecognition();
        
        // Continuous true allows us to keep listening until WE decide to stop (the 3s timer)
        recognition.continuous = true; 
        recognition.interimResults = true; // Show results while talking
        recognition.lang = 'en-US';

        recognition.onstart = () => {
             // Start the 3 second safety timer immediately. 
             // If user says nothing for 3s, we stop.
             resetSilenceTimer();
        };

        recognition.onresult = (event) => {
            // User spoke -> Reset the 3-second timer
            resetSilenceTimer();

            // Reconstruct the full transcript from this recording session
            let currentSessionTranscript = '';
            for (let i = 0; i < event.results.length; ++i) {
                currentSessionTranscript += event.results[i][0].transcript;
            }

            if (promptInput) {
                // Combine what was there before (baseInputText) + new speech
                // Add a space if we are appending to existing text
                const separator = (baseInputText.trim().length > 0 && currentSessionTranscript.trim().length > 0) ? " " : "";
                promptInput.value = baseInputText + separator + currentSessionTranscript;
                
                updateButtonState('idle'); 
            }
        };

        recognition.onend = () => {
            stopRecording();
        };

        recognition.onerror = (event) => {
            console.error("Speech error", event.error);
            stopRecording();
        };
    } else {
        console.warn("Speech Recognition API not supported in this browser.");
    }
    
    // --- INPUT LISTENER FOR ICON SWAP ---
    if (promptInput) {
        promptInput.addEventListener("input", () => {
            updateButtonState('idle');
        });
    }

    // INITIAL BUTTON CHECK
    updateButtonState('idle');
    
    // --- MOBILE LOGIC ---
    if (window.innerWidth <= 768) {
        if (mainSidebar) mainSidebar.classList.add('collapsed');
        if (codeCanvas) {
            codeCanvas.classList.add('collapsed');
        }
    }
    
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

    if (codeCanvas && openCodeCanvasBtn) {
        const toggleRightSidebar = () => {
            codeCanvas.classList.toggle("collapsed");
            openCodeCanvasBtn.classList.toggle("active", !codeCanvas.classList.contains("collapsed"));
        };
        openCodeCanvasBtn.addEventListener('click', toggleRightSidebar);
        openCodeCanvasBtn.style.display = 'flex';
    }

    // --- SEARCH LOGIC ---
    if (searchBtn && searchInput) {
        searchBtn.addEventListener("click", () => {
            searchBtn.style.display = "none";
            searchInput.style.display = "block";
            searchInput.focus();
        });

        searchInput.addEventListener("blur", () => {
            // Hide input and show button if empty
            if (searchInput.value.trim() === "") {
                searchInput.style.display = "none";
                searchBtn.style.display = "flex";
            }
        });

        searchInput.addEventListener("input", (e) => {
            const term = e.target.value.toLowerCase();
            const items = document.querySelectorAll(".history-item");
            
            items.forEach(item => {
                const title = item.textContent.toLowerCase();
                if (title.includes(term)) {
                    item.style.display = "block";
                } else {
                    item.style.display = "none";
                }
            });
        });
    }

    // --- CUSTOM MODE SELECTOR LOGIC ---
    const modeTrigger = document.getElementById("modeTrigger");
    const modeMenu = document.getElementById("modeMenu");
    const modeOptions = document.querySelectorAll(".mode-option");
    const hiddenInput = document.getElementById("modeSelector");
    const currentModeText = document.getElementById("currentModeText");
    const currentModeIcon = document.getElementById("currentModeIcon");

    if (modeTrigger && modeMenu) {
        // Toggle Menu
        modeTrigger.addEventListener("click", (e) => {
            e.stopPropagation();
            modeMenu.classList.toggle("show");
            modeTrigger.classList.toggle("active");
        });

        // Handle Selection
        modeOptions.forEach(option => {
            option.addEventListener("click", (e) => {
                e.stopPropagation();
                
                // 1. Update UI Selection State
                modeOptions.forEach(opt => opt.classList.remove("selected"));
                option.classList.add("selected");

                // 2. Get Data
                const value = option.dataset.value;
                const title = option.querySelector(".mode-option-title").textContent;
                const iconHTML = option.querySelector(".mode-option-icon").innerHTML;

                // 3. Update Trigger & Hidden Input
                if (hiddenInput) hiddenInput.value = value;
                if (currentModeText) currentModeText.textContent = title;
                if (currentModeIcon) {
                    currentModeIcon.innerHTML = iconHTML;
                    // 4. Colorize Trigger Icon based on mode
                    if(value === 'momentum') currentModeIcon.style.color = '#FFD700'; // Gold
                    else if(value === 'precision') currentModeIcon.style.color = '#4D6BFE'; // Blue
                    else currentModeIcon.style.color = ''; // Default
                }

                // 5. Close Menu
                modeMenu.classList.remove("show");
                modeTrigger.classList.remove("active");
            });
        });

        // Close when clicking outside
        document.addEventListener("click", (e) => {
            if (!modeTrigger.contains(e.target) && !modeMenu.contains(e.target)) {
                modeMenu.classList.remove("show");
                modeTrigger.classList.remove("active");
            }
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
    if (settingsMenu && settingsMenu.classList.contains("show") && !settingsMenu.contains(e.target) && e.target !== settingsBtn) {
        settingsMenu.classList.remove("show");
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
            currentChatTitle = "New Chat";
            refreshCodeCanvas(); 
            
            closeDeleteModal();
            loadMainGreeting(); // Reload greeting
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
                }
            } else {
                if(openAuthBtn) openAuthBtn.style.display = 'flex';
                if(userTopProfile) userTopProfile.style.display = 'none';
            }
        }
    } catch(e) {}
}

/* =============================================================================
  FILE UPLOAD LOGIC (UPDATED FOR MULTIMODAL)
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
            
            // Logic to handle Images vs Text
            const isImage = file.type.startsWith('image/');
            
            const fileObj = {
                name: file.name,
                type: isImage ? 'image' : 'text',
                content: null
            };
            
            attachedFiles.push(fileObj);

            if (isImage) {
                // FIX FOR AMAZON NOVA: Convert all images to standard JPEG to avoid MIME type errors
                const reader = new FileReader();
                reader.onload = (ev) => {
                    const img = new Image();
                    img.onload = () => {
                        const canvas = document.createElement('canvas');
                        canvas.width = img.width;
                        canvas.height = img.height;
                        const ctx = canvas.getContext('2d');
                        ctx.drawImage(img, 0, 0);
                        
                        // Force JPEG format at 0.9 quality
                        fileObj.content = canvas.toDataURL('image/jpeg', 0.9);
                        renderAttachments();
                    };
                    img.src = ev.target.result;
                };
                reader.readAsDataURL(file); 
            } else {
                // Handle text files normally
                const reader = new FileReader();
                reader.onload = (ev) => {
                    fileObj.content = ev.target.result; 
                    renderAttachments();
                };
                reader.readAsText(file);
            }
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
            
            // Remove Button (Floating X)
            const removeBtn = document.createElement("div");
            removeBtn.className = "attachment-remove";
            removeBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`;
            removeBtn.onclick = (e) => {
                e.stopPropagation(); // Prevent triggering file open if we add that later
                attachedFiles.splice(index, 1);
                renderAttachments();
            };
            chip.appendChild(removeBtn);

            if (file.type === 'image' && file.content) {
                // IMAGE STYLE: Thumbnail fill
                chip.className = "attachment-chip";
                const img = document.createElement("img");
                img.src = file.content;
                chip.appendChild(img);
            } else {
                // FILE STYLE: Icon + Name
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
    } else {
        attachmentArea.classList.remove("show");
    }
}

async function loadSidebar() {
    if(!historyListEl) return;
    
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

    if(historyListEl) historyListEl.innerHTML = ""; 

    const seenIds = new Set();
    
    savedChats.forEach(chat => {
        if (seenIds.has(chat.chatId)) return;
        seenIds.add(chat.chatId);

        const div = document.createElement("div");
        div.className = "history-item";
        if(chat.chatId === currentChatId) div.classList.add("active");
        
        div.textContent = (chat.title && chat.title.trim() !== "") ? chat.title : "Untitled";
        div.onclick = () => loadConversation(chat.chatId);

        if (historyListEl) historyListEl.appendChild(div);
    });

    // Re-apply search filter if needed
    if(searchInput && searchInput.value.trim() !== "") {
        const term = searchInput.value.toLowerCase();
        Array.from(historyListEl.children).forEach(item => {
            const title = item.textContent.toLowerCase();
            if (title.includes(term)) item.style.display = "block";
            else item.style.display = "none";
        });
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
            chats[index].title = currentChatTitle; 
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

    let data = null;

    if(isLoggedIn) {
        const res = await fetch(`/api/history/${chatId}`);
        if(res.ok) data = await res.json();
    } else {
        const chats = JSON.parse(localStorage.getItem("archimedes_chats") || "[]");
        data = chats.find(c => c.chatId === chatId);
    }

    if(data) {
        currentChatId = chatId;
        chatHistory = data.history || [];
        currentChatTitle = data.title || "New Chat";
        
        attachedFiles = []; 
        renderAttachments();
        
        if(messagesEl) {
            messagesEl.innerHTML = "";
            messagesEl.classList.remove("empty");
            
            chatHistory.forEach(msg => {
                appendMessage(msg.content, msg.role);
            });
            messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
        }
        refreshCodeCanvas();
    }
    loadSidebar();
}

if(newBtn) {
    newBtn.addEventListener("click", () => { 
        if (isGenerating) return;
        if(messagesEl) messagesEl.innerHTML = ""; 
        
        showEmptyState(true); 
        loadMainGreeting(); // Load Easter eggs on new chat
        
        if(promptInput) promptInput.value = ""; 
        chatHistory = []; 
        attachedFiles = []; 
        renderAttachments();
        currentChatId = generateUUID(); 
        currentChatTitle = "New Chat"; 
        
        refreshCodeCanvas(); 
        if(promptInput) promptInput.focus();
        loadSidebar();
    });
}

if (sendBtn) {
    sendBtn.addEventListener("click", (e) => {
        e.preventDefault(); // Always prevent default first

        // 1. If Generating -> STOP
        if (isGenerating) {
            e.stopPropagation();
            stopGeneration();
            return;
        }

        // 2. If Input has text -> SEND
        const hasText = promptInput.value.trim().length > 0;
        if (hasText) {
            onSubmit(e); // Trigger the submit function manually
            return;
        }

        // 3. If Input empty -> TOGGLE MIC
        if (isRecording) {
            stopRecording();
        } else {
            startRecording();
        }
    });
}

if (promptForm) {
    promptForm.addEventListener("submit", onSubmit);
}

function updateButtonState(state) {
    if (!sendBtn) return;
    
    // PRIORITY 1: Generating (Show Stop Square)
    if (state === 'loading') {
        isGenerating = true;
        sendBtn.innerHTML = ICON_STOP;
        sendBtn.classList.remove('recording');
        sendBtn.classList.remove('can-send'); // Remove send color
        return;
    } 
    
    isGenerating = false;

    // PRIORITY 2: Input has Text (Show Send Plane)
    const hasText = promptInput && promptInput.value.trim().length > 0;
    if (hasText) {
        sendBtn.innerHTML = ICON_SEND;
        sendBtn.classList.remove('recording');
        sendBtn.classList.add('can-send'); // Add send color
        return;
    }

    // PRIORITY 3: Input Empty (Show Mic)
    // If not supported, keep Send icon, otherwise Mic
    if (recognition) {
        sendBtn.innerHTML = ICON_MIC;
        sendBtn.classList.remove('can-send'); // Back to gray
        if (isRecording) {
            sendBtn.classList.add('recording');
        } else {
            sendBtn.classList.remove('recording');
        }
    } else {
        sendBtn.innerHTML = ICON_SEND; // Fallback if no speech API
        sendBtn.classList.remove('can-send');
    }
}

function stopGeneration() {
    if (abortController) {
        abortController.abort();
        abortController = null;
        updateButtonState('idle');
        refreshCodeCanvas();
    }
}

/* --- ANCIENT MANUSCRIPT FUNCTIONS --- */
function startRollingText() {
    if (rollingTextInterval) clearInterval(rollingTextInterval);
    
    // Ensure there is a visible item to animate. 
    // If it's a new chat, the sidebar might be empty, so we inject a temp placeholder.
    let activeItem = document.querySelector('.history-item.active');
    if (!activeItem && historyListEl) {
        const tempItem = document.createElement('div');
        tempItem.className = 'history-item active';
        tempItem.textContent = "New Chat";
        historyListEl.prepend(tempItem);
    }

    rollingTextInterval = setInterval(() => {
        // We query the selector every tick. This ensures that if loadSidebar() 
        // rebuilds the DOM (e.g., when title is generated), we immediately 
        // latch onto the new element without stopping the animation.
        const target = document.querySelector('.history-item.active');
        if (target) {
            target.classList.add('deciphering');
            let text = "";
            // Generate a random length string of ancient chars
            const len = Math.floor(Math.random() * 5) + 8; 
            for(let i=0; i<len; i++) {
                text += ancientChars[Math.floor(Math.random() * ancientChars.length)];
            }
            target.textContent = text;
        }
    }, 80); // 80ms speed
}

function stopRollingText() {
    if (rollingTextInterval) {
        clearInterval(rollingTextInterval);
        rollingTextInterval = null;
    }
    // Remove the class from the active item
    const target = document.querySelector('.history-item.active');
    if (target) {
        target.classList.remove('deciphering');
    }
    // Reload sidebar to ensure the real title (or "New Chat") is restored properly
    loadSidebar();
}

async function onSubmit(e){
  e.preventDefault();
  if (isGenerating) return;

  let rawInput = promptInput.value.trim();
  let enhancedPrompt = rawInput;
  let hasContent = !!rawInput;

  const textFiles = attachedFiles.filter(f => f.type === 'text');
  const imageFiles = attachedFiles.filter(f => f.type === 'image');

  // Append text files to prompt
  if (textFiles.length > 0) {
      const fileBlock = textFiles.map(f => 
          `\n\nFile: ${f.name}\n\`\`\`\n${f.content}\n\`\`\`\n`
      ).join("");
      enhancedPrompt = (enhancedPrompt ? enhancedPrompt : "Analyze the attached files.") + fileBlock;
      hasContent = true;
  }

  // Allow submission if images exist even if text is empty
  if (imageFiles.length > 0) hasContent = true;

  if (!hasContent) return;
  
  // CAPTURE MODE from Hidden Input
  const modeInput = document.getElementById("modeSelector");
  const selectedMode = modeInput ? modeInput.value : "momentum"; 

  updateButtonState('loading');
  startRollingText(); // <--- START ROLLING TEXT HERE
  abortController = new AbortController();

  let userDisplay = rawInput || (imageFiles.length > 0 ? "Analyze this image." : "Analyze the attached files.");
  
  // Prepare visual list of attachments for the chat bubble
  const attNames = attachedFiles.map(f => f.name).join(', ');
  if (attachedFiles.length > 0) {
      userDisplay += ` <br><span style="font-size:11px; opacity:0.7;">[Attached: ${attNames}]</span>`;
  }

  // 1. Capture user msg, DON'T scroll bottom yet
  const userMsgDiv = appendMessage(userDisplay, "user", false);
  
  // Push text to history (Text only for history to keep it light)
  chatHistory.push({ role: "user", content: enhancedPrompt });
  
  // Extract Base64 strings for images
  const imagesPayload = imageFiles.map(f => f.content);

  promptInput.value = "";
  attachedFiles = [];
  renderAttachments();
  
  showEmptyState(false); 

  // 2. Capture bot msg, DON'T scroll bottom yet
  const botMsgDiv = appendMessage("", "bot", false);
  
  const thinkingHTML = `
      <div class="thinking-container" onclick="this.classList.toggle('expanded')">
          <div class="thinking-header">
              <div class="thinking-icon">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path></svg>
              </div>
              <div class="thinking-label">Reasoning...</div>
              <div class="thinking-chevron">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
              </div>
          </div>
          <div class="thinking-body"></div>
      </div>
      <div class="sources-area"></div>
      <div class="message-content"></div>
  `;
  botMsgDiv.innerHTML = thinkingHTML;

  // 3. Scroll to the User's Message (Start of the interaction)
  // Use a slight timeout to ensure DOM render before scroll
  setTimeout(() => {
    userMsgDiv.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, 50);

  const thinkingContainer = botMsgDiv.querySelector('.thinking-container');
  const thinkingLabel = botMsgDiv.querySelector('.thinking-label');
  const thinkingBody = botMsgDiv.querySelector('.thinking-body');
  const sourcesArea = botMsgDiv.querySelector('.sources-area');
  const messageContent = botMsgDiv.querySelector('.message-content');
  const thinkingIcon = botMsgDiv.querySelector('.thinking-icon');

  try {
    const historyPayload = chatHistory.slice(0, -1).slice(-8);

    const response = await fetch(apiBase + "/api/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ 
          prompt: enhancedPrompt, 
          history: historyPayload,
          mode: selectedMode,
          images: imagesPayload // SEND IMAGES TO API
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
             thinkingLabel.textContent = data.status.replace("...", "");
             const step = document.createElement("div");
             step.className = "thinking-step";
             step.innerHTML = `<span>›</span> <span>${data.status}</span>`;
             thinkingBody.appendChild(step);
             if (thinkingContainer.classList.contains('expanded')) {
                 thinkingBody.scrollTop = thinkingBody.scrollHeight;
             }
          }
          else if (data.thinking) {
              thinkingBody.appendChild(document.createTextNode(data.thinking));
              if (thinkingContainer.classList.contains('expanded')) {
                  thinkingBody.scrollTop = thinkingBody.scrollHeight;
              }
          }
          else if (data.sources) {
              renderSources(data.sources, sourcesArea);
          }
          else if (data.chunk) {
            if (isFirstChunk) {
              thinkingLabel.textContent = "Finished";
              thinkingIcon.style.animation = 'none';
              thinkingIcon.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4D6BFE" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg>`;
              
              if (sourcesArea.classList.contains('show')) {
                  thinkingContainer.style.display = 'none';
              }
              
              isFirstChunk = false;
            }
            finalFullText += data.chunk;
            const frag = renderMessageContent(finalFullText);
            
            messageContent.innerHTML = "";
            messageContent.appendChild(frag);

            messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
            refreshCodeCanvas(finalFullText); 
          }
          else if (data.title) {
              saveCurrentChat(data.title); 
          }
          else if (data.error) {
             messageContent.innerHTML += `<br><span style="color:#ff4d4d">Error: ${data.error}</span>`;
          }
        } catch (err) { console.error("Stream parse error", err); }
      }
    }
    
    // Auto-hide thinking if minimal
    if (thinkingBody.innerText.length < 10) {
        thinkingContainer.style.display = 'none';
    }

    chatHistory.push({ role: "bot", content: finalFullText });
    saveCurrentChat(null); 
    refreshCodeCanvas();

  } catch(err){
    if (err.name === 'AbortError') {
        messageContent.innerHTML += "<br><span style='color:#8e8ea0; font-size:12px'>Generation stopped.</span>";
    } else {
        console.error("Submit error", err);
        messageContent.innerHTML += "<br><span style='color:#ff4d4d'>Server error or connection lost.</span>";
    }
    if (thinkingContainer) thinkingContainer.classList.add('expanded');
    
  } finally {
    updateButtonState('idle');
    stopRollingText(); // <--- STOP ROLLING TEXT HERE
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
    messagesEl.classList.add("empty");
    // CHANGED: Source updated to logo-plus.png
    messagesEl.innerHTML = `
      <div class="empty-state">
        <div class="logo-glow-container"><img src="logo-plus.png" alt="" class="empty-logo" /></div>
        <h2 id="mainGreeting">&nbsp;</h2>
      </div>`;
    // Ensure we reload the greeting logic whenever we show the empty state
    setTimeout(loadMainGreeting, 100);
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

    const infoString = match[1] ? match[1].trim() : 'Code Snippet';
    const codeText = match[2].replace(/\n$/, ""); 

    // Always show placeholders for code in chat, move real code to canvas
    const placeholder = document.createElement("div");
    placeholder.className = "code-placeholder-in-chat";
    placeholder.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <polyline points="9 18 15 12 9 6"></polyline>
        </svg>
        <span>${escapeHtml(infoString)} moved to Code Canvas</span>
    `;
    placeholder.onclick = () => {
        if (codeCanvas && codeCanvas.classList.contains("collapsed")) {
            if(openCodeCanvasBtn) openCodeCanvasBtn.click();
        }
    };
    frag.appendChild(placeholder);
    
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
      } else {
          const div = document.createElement("div");
          div.innerHTML = formatText(remainder); 
          frag.appendChild(div);
      }
  }
  return frag;
}

function appendMessage(text, role = "bot", autoScroll = true){
  const targetEl = messagesEl;
  if (!targetEl) return null;

  if(targetEl.classList.contains("empty")){
    targetEl.innerHTML = "";
    targetEl.classList.remove("empty");
  }
  const div = document.createElement("div");
  div.className = `message ${role === "user" ? "user" : "bot"}`;
  if(!text) { targetEl.appendChild(div); return div; }
  
  if (role === 'bot') {
      const msgContent = document.createElement('div');
      msgContent.className = 'message-content';
      msgContent.appendChild(renderMessageContent(text));
      div.appendChild(msgContent);
  } else {
      div.innerHTML = text;
  }
  targetEl.appendChild(div);
  
  // Only scroll if autoScroll is true (default)
  if (autoScroll) {
    targetEl.scrollTo({ top: targetEl.scrollHeight, behavior: 'smooth' });
  }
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
        const lang = langMap[ext] || ext;
        fileModalCode.classList.add(`language-${lang}`);
    }

    if (window.hljs) window.hljs.highlightElement(fileModalCode);
    fileModal.classList.add("active");
}

if (closeFileModalBtn) closeFileModalBtn.addEventListener("click", () => fileModal.classList.remove("active"));
if (closeFileModalOverlay) closeFileModalOverlay.addEventListener("click", () => fileModal.classList.remove("active"));

// --- GREETING & EASTER EGGS LOGIC ---
async function loadMainGreeting() {
    try {
        const res = await fetch('/api/greetings');
        if (res.ok) {
            const data = await res.json();
            const greetingEl = document.getElementById("mainGreeting");
            if (greetingEl) {
                // Set the text from API
                greetingEl.textContent = data.greeting;
                
                // Trigger the fade-in
                greetingEl.classList.add("visible");
                
                // Create or reset subtext element
                let subText = document.querySelector("#mainGreeting + p");
                if (!subText) {
                    subText = document.createElement("p");
                    subText.style.color = "var(--text-muted)";
                    subText.style.marginTop = "10px";
                    greetingEl.after(subText);
                }
                
                // Default subtext from API
                if (data.subtext) {
                    subText.textContent = data.subtext;
                } else {
                    subText.textContent = "";
                }
                
                // Easter Egg Overrides
                if (data.greeting === "What If - Upside Down") {
                    document.body.classList.add("inverted-mode");
                    if (fixBtn) fixBtn.style.display = "flex";
                    subText.textContent = "Maybe Everything could be fixed";
                    subText.classList.add("text-normal");
                } 
                else if (data.greeting === "What If - Mirror World") {
                    document.body.classList.add("mirror-mode");
                    if (fixBtn) {
                        fixBtn.style.display = "flex";
                        fixBtn.textContent = "Shatter Mirror"; 
                    }
                    subText.textContent = "Objects in mirror are closer than they appear";
                }
                else if (data.greeting === "ZERO GRAVITY") {
                    document.body.classList.add("zero-gravity-mode");

                    if (fixBtn) {
                        fixBtn.style.display = "flex";
                        fixBtn.textContent = "Restore Gravity";
                        fixBtn.style.zIndex = "99999"; 
                    }
                    subText.textContent = "Hold on to something!";
                    
                    gravityIntervals.forEach(clearInterval);
                    gravityIntervals = [];

                    const targets = document.querySelectorAll('.btn, .brand-logo, .history-item, .message, input, h1, h2, svg, img');
                    
                    targets.forEach(el => {
                        if (el === fixBtn || el.contains(fixBtn)) return; 
                        const rect = el.getBoundingClientRect();
                        if (!el.dataset.origStyle) el.dataset.origStyle = el.getAttribute('style') || '';
                        
                        el.dataset.homeX = rect.left;
                        el.dataset.homeY = rect.top;
                        
                        el.style.width = rect.width + 'px';
                        el.style.height = rect.height + 'px';
                        el.style.position = 'fixed';
                        el.style.left = rect.left + 'px';
                        el.style.top = rect.top + 'px';
                        el.style.margin = '0'; 
                        el.style.zIndex = '50';
                        
                        const duration = (3 + Math.random() * 3); 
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
                        
                        setTimeout(move, 50);
                        const id = setInterval(move, duration * 1000);
                        gravityIntervals.push(id);
                    });

                    const autoStop = setTimeout(() => {
                        resetEasterEggs();
                        greetingEl.textContent = "How can I assist you today?";
                    }, 60000); 
                    gravityIntervals.push(autoStop);
                }
                else {
                    resetEasterEggs();
                }
            }
        }
    } catch (e) {
        console.error("Could not load greetings", e);
        // Fallback
        const greetingEl = document.getElementById("mainGreeting");
        if(greetingEl) {
            greetingEl.textContent = "How can I assist you today?";
            greetingEl.classList.add("visible");
        }
    }
}

function resetEasterEggs() {
    document.body.classList.remove("inverted-mode");
    document.body.classList.remove("mirror-mode"); 
    document.body.classList.remove("zero-gravity-mode");
    
    gravityIntervals.forEach(id => clearInterval(id));
    gravityIntervals = [];

    const targets = document.querySelectorAll('*');
    targets.forEach(el => {
        if (el.dataset.origStyle !== undefined && el.dataset.homeX) {
            el.style.transition = 'all 1.5s cubic-bezier(0.25, 1, 0.5, 1)';
            el.style.left = el.dataset.homeX + 'px';
            el.style.top = el.dataset.homeY + 'px';
            el.style.transform = 'rotate(0deg)';
            el.style.opacity = '1';
        }
    });

    setTimeout(() => {
        targets.forEach(el => {
            if (el.dataset.origStyle !== undefined) {
                el.setAttribute('style', el.dataset.origStyle);
                delete el.dataset.origStyle;
                delete el.dataset.homeX;
                delete el.dataset.homeY;
            }
        });
    }, 1500); 
    
    if (fixBtn) {
        fixBtn.style.display = "none";
        fixBtn.textContent = "Fix Everything"; 
    }
}

// Updated Fix Button Logic
if (fixBtn) {
    fixBtn.addEventListener("click", () => {
        let msg = "System Restored.";

        if (document.body.classList.contains("inverted-mode")) {
            msg = "World orientation restored.";
        } else if (document.body.classList.contains("mirror-mode")) {
            msg = "Mirror shattered. Reality stabilized.";
        } else if (document.body.classList.contains("zero-gravity-mode")) {
            msg = "Gravity checked out, I'm back.";
        }

        resetEasterEggs();
        
        // Use timeout to ensure reset animation plays first
        setTimeout(() => {
            if(mainGreeting) mainGreeting.textContent = msg;
            // Clear subtext on fix
            let subText = document.querySelector("#mainGreeting + p");
            if(subText) subText.textContent = "";
        }, 1600);
    });
}

// ---------- Code Canvas Logic ----------
function refreshCodeCanvas(streamingContent = null) {
    if (!codeCanvasList) return;
    
    codeCanvasList.innerHTML = "";
    const blocks = [];
    const codeBlockRegex = /```([^\n]*)\n?([\s\S]*?)```/g;
    
    chatHistory.forEach(msg => {
        if (msg.role === 'bot') {
            let match;
            codeBlockRegex.lastIndex = 0;
            while ((match = codeBlockRegex.exec(msg.content)) !== null) {
                parseAndPushBlock(match, blocks);
            }
        }
    });

    if (streamingContent) {
        let match;
        codeBlockRegex.lastIndex = 0;
        while ((match = codeBlockRegex.exec(streamingContent)) !== null) {
            parseAndPushBlock(match, blocks);
        }
    }

    if (blocks.length === 0) {
        codeCanvasList.innerHTML = `<div style="padding:10px; color:#6b7280; font-size:12px; font-style:italic;">No code generated yet.</div>`;
        return;
    }

    if (codeCanvas && codeCanvas.classList.contains("collapsed") && blocks.length > 0) {
        if (window.innerWidth > 768 && openCodeCanvasBtn) openCodeCanvasBtn.click();
    }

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
        viewBtn.textContent = 'View';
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
        
        const pre = document.createElement('pre');
        const codeEl = document.createElement('code');
        
        let langClass = 'plaintext';
        if (block.lang && block.lang !== 'txt') langClass = block.lang.toLowerCase();
        else if (block.name && block.name.includes('.')) {
            const ext = block.name.split('.').pop().toLowerCase();
            const langMap = { 'js': 'javascript', 'py': 'python', 'html': 'xml', 'css': 'css' };
            langClass = langMap[ext] || ext;
        }

        codeEl.className = `language-${langClass}`;
        const previewContent = block.code.split('\n').slice(0, 50).join('\n');
        codeEl.textContent = previewContent;
        
        pre.appendChild(codeEl);
        snippet.appendChild(pre);
        
        if (window.hljs) try { hljs.highlightElement(codeEl); } catch (e) {}

        fileWrap.appendChild(header);
        fileWrap.appendChild(snippet);
        codeCanvasList.appendChild(fileWrap);
    });
}

function parseAndPushBlock(match, blocksArray) {
    const infoLine = match[1] ? match[1].trim() : "Snippet";
    const code = match[2];
    
    let filename = infoLine;
    if (infoLine.includes(' ')) {
       const parts = infoLine.split(' ');
       const filePart = parts.find(p => p.includes('.'));
       filename = filePart || infoLine; 
    }
    const rawLang = infoLine.split(' ')[0] || '';
    
    blocksArray.push({
        name: filename,
        code: code.trim(),
        lang: rawLang.toLowerCase() || 'txt' 
    });
}

function escapeHtml(unsafe) {
    return unsafe.replace(/[&<>"']/g, function(m) {
      return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":"&#039;"})[m];
    });
}

function renderSources(sources, container) {
    if (!sources || sources.length === 0 || !container) return;
    
    container.innerHTML = "";
    container.classList.add("show");
    
    sources.forEach((source, index) => {
        // Extract domain name (e.g., skysports.com)
        let domain = source.url;
        try {
            const urlObj = new URL(source.url);
            domain = urlObj.hostname.replace('www.', '');
        } catch(e) {}

        const chip = document.createElement("a");
        chip.className = "source-chip";
        chip.href = source.url;
        chip.target = "_blank";
        chip.rel = "noopener noreferrer";
        
        // Favicon image using Google's S2 service
        const favUrl = `https://www.google.com/s2/favicons?domain=${domain}&sz=32`;
        
        chip.innerHTML = `
            <span class="source-index">${index + 1}</span>
            <img src="${favUrl}" class="source-favicon" onerror="this.style.display='none'" />
            <span class="source-title">${domain}</span>
        `;
        
        container.appendChild(chip);
    });
}

function startRecording() {
    if (!recognition) return;
    try {
        isRecording = true;
        
        // Save whatever text was already there so we append, not overwrite
        baseInputText = promptInput.value;
        
        recognition.start();
        updateButtonState('idle'); // Updates UI to red pulse
        promptInput.placeholder = "Listening...";
    } catch (e) {
        console.error(e);
        stopRecording();
    }
}

function stopRecording() {
    if (!recognition) return;
    isRecording = false;
    recognition.stop();
    
    // Clear timer when manually stopped or auto-stopped
    if(silenceTimer) clearTimeout(silenceTimer);
    silenceTimer = null;
    
    updateButtonState('idle'); // Updates UI back to normal
    promptInput.placeholder = "Ask Archimedes";
    promptInput.focus();
}

// Helper to reset the 3s auto-stop timer
function resetSilenceTimer() {
    if(silenceTimer) clearTimeout(silenceTimer);
    silenceTimer = setTimeout(() => {
        stopRecording();
    }, 3000); // 3 seconds
}