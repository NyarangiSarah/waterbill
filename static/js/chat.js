class ChatManager {
    constructor() {
        // Only initialize if chat is enabled for this page
        if (!this.shouldEnableChat()) return;
        
        this.isOpen = false;
        this.unreadCount = 0;
        this.messages = [];
        
        this.init();
    }

    shouldEnableChat() {
        // Check if chat is enabled via data attribute
        const hasDataAttribute = document.body.hasAttribute('data-enable-chat');
        
        // Check if current page path should have chat
        const path = window.location.pathname;
        const chatEnabledPaths = [
            '/',              // Home page
            '/about',         // About page
            '/contact',       // Contact page
            '/services'       // Services page
        ];
        
        return hasDataAttribute || chatEnabledPaths.includes(path);
    }

    init() {
        // Create and append chat button
        this.createChatButton();
        
        // Create and append chat area
        this.createChatArea();
        
        // Add event listeners
        this.addEventListeners();
        
        // Initialize with a welcome message
        this.addMessage('Hello! How can we help you today?', 'support');
    }

    createChatButton() {
        const button = document.createElement('button');
        button.className = 'chat-button';
        button.innerHTML = `
            <i class="fi fi-rs-messages"></i>
            <span class="notification-badge">0</span>
        `;
        document.body.appendChild(button);
        this.chatButton = button;
        this.notificationBadge = button.querySelector('.notification-badge');
    }

    createChatArea() {
        const chatArea = document.createElement('div');
        chatArea.className = 'chat-area';
        chatArea.innerHTML = `
            <div class="chat-header">
                <h3>Chat with Us</h3>
                <button class="close-btn">
                    <i class="fi fi-rs-cross"></i>
                </button>
            </div>
            <div class="chat-messages"></div>
            <div class="chat-input">
                <input type="text" placeholder="Type your message..." />
                <button>
                    <i class="fi fi-rs-paper-plane"></i>
                </button>
            </div>
        `;
        document.body.appendChild(chatArea);
        this.chatArea = chatArea;
        this.messagesContainer = chatArea.querySelector('.chat-messages');
        this.input = chatArea.querySelector('input');
    }

    addEventListeners() {
        // Toggle chat on button click
        this.chatButton.addEventListener('click', () => this.toggleChat());
        
        // Close chat when close button is clicked
        this.chatArea.querySelector('.close-btn').addEventListener('click', () => this.toggleChat());
        
        // Send message on button click
        this.chatArea.querySelector('.chat-input button').addEventListener('click', () => this.sendMessage());
        
        // Send message on Enter key
        this.input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                this.sendMessage();
            }
        });

        // Handle theme changes
        document.addEventListener('themeChanged', (e) => {
            this.updateTheme(e.detail.theme);
        });
    }

    updateTheme(theme) {
        // Add any theme-specific adjustments here if needed
        this.chatArea.setAttribute('data-theme', theme);
    }

    toggleChat() {
        this.isOpen = !this.isOpen;
        this.chatArea.classList.toggle('active', this.isOpen);
        
        if (this.isOpen) {
            this.input.focus();
            this.resetUnreadCount();
        }
    }

    sendMessage() {
        const message = this.input.value.trim();
        if (!message) return;

        // Add user message
        this.addMessage(message, 'user');
        
        // Clear input
        this.input.value = '';
        
        // Simulate response (replace with actual API call)
        setTimeout(() => {
            this.addMessage('Thank you for your message. Our team will get back to you soon!', 'support');
        }, 1000);
    }

    addMessage(text, type) {
        const message = document.createElement('div');
        message.className = `chat-message ${type}`;
        message.textContent = text;
        this.messagesContainer.appendChild(message);
        
        // Scroll to bottom
        this.messagesContainer.scrollTop = this.messagesContainer.scrollHeight;
        
        // If chat is closed and it's a support message, increment unread count
        if (!this.isOpen && type === 'support') {
            this.incrementUnreadCount();
        }
        
        // Store message
        this.messages.push({ text, type, timestamp: new Date() });
    }

    incrementUnreadCount() {
        this.unreadCount++;
        this.notificationBadge.textContent = this.unreadCount;
        this.notificationBadge.classList.add('active');
    }

    resetUnreadCount() {
        this.unreadCount = 0;
        this.notificationBadge.textContent = '0';
        this.notificationBadge.classList.remove('active');
    }
}

// Initialize chat when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    new ChatManager();
}); 