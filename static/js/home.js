// Theme Switcher
class ThemeSwitcher {
    constructor() {
        this.theme = localStorage.getItem('theme') || 'light';
        this.toggleButton = document.querySelector('.theme-switch');
        this.init();
    }

    init() {
        // Set initial theme
        document.documentElement.setAttribute('data-theme', this.theme);
        
        // Add click event listener
        if (this.toggleButton) {
            this.toggleButton.addEventListener('click', () => this.toggleTheme());
        }
    }

    toggleTheme() {
        this.theme = this.theme === 'light' ? 'dark' : 'light';
        document.documentElement.setAttribute('data-theme', this.theme);
        localStorage.setItem('theme', this.theme);
    }
}

// Hero Section Particle Animation
class HeroParticle {
    constructor() {
        this.canvas = document.getElementById('particleCanvas');
        if (!this.canvas) return;
        
        this.ctx = this.canvas.getContext('2d');
        this.particles = [];
        // Characters to use for the animation
        this.chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!@#$%^&*()_+-=[]{}|;:,.<>?';
        this.init();
    }

    init() {
        this.setCanvasSize();
        window.addEventListener('resize', () => this.handleResize());
        this.createParticles();
        this.animate();
    }

    setCanvasSize() {
        this.canvas.width = window.innerWidth;
        this.canvas.height = window.innerHeight;
    }

    handleResize() {
        this.setCanvasSize();
        this.particles = [];
        this.createParticles();
    }

    createParticles() {
        for (let i = 0; i < 100; i++) {
            this.particles.push({
                x: Math.random() * this.canvas.width,
                y: Math.random() * this.canvas.height,
                speed: 0.5 + Math.random(),
                char: this.chars[Math.floor(Math.random() * this.chars.length)],
                fontSize: Math.floor(Math.random() * 10) + 10 // Random font size between 10 and 20
            });
        }
    }

    animate() {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        
        this.particles.forEach(particle => {
            particle.y -= particle.speed;
            if (particle.y < 0) {
                particle.y = this.canvas.height;
                particle.char = this.chars[Math.floor(Math.random() * this.chars.length)]; // New random character
            }

            this.ctx.font = `${particle.fontSize}px monospace`;
            this.ctx.fillStyle = 'rgba(255, 255, 255, 0.5)';
            this.ctx.fillText(particle.char, particle.x, particle.y);
        });

        requestAnimationFrame(() => this.animate());
    }
}

// Tab Switching
class TabManager {
    constructor(container) {
        this.container = container;
        this.tabs = container.querySelectorAll('.tab-btn');
        this.panes = container.querySelectorAll('.tab-pane');
        this.init();
    }

    init() {
        this.tabs.forEach(tab => {
            tab.addEventListener('click', () => {
                this.setActiveTab(tab);
            });
        });
    }

    setActiveTab(activeTab) {
        this.tabs.forEach(tab => tab.classList.remove('active'));
        this.panes.forEach(pane => pane.classList.remove('active'));

        activeTab.classList.add('active');
        const paneId = activeTab.getAttribute('data-tab');
        document.getElementById(paneId).classList.add('active');
    }
}

// Carousel
class Carousel {
    constructor(container) {
        this.container = container;
        this.track = container.querySelector('.carousel-track');
        this.slides = container.querySelectorAll('.testimonial-card');
        this.prevBtn = container.querySelector('.prev-btn');
        this.nextBtn = container.querySelector('.next-btn');
        this.currentIndex = 0;
        this.init();
    }

    init() {
        this.prevBtn.addEventListener('click', () => this.prev());
        this.nextBtn.addEventListener('click', () => this.next());
        this.updateSlidePosition();
    }

    updateSlidePosition() {
        this.track.style.transform = `translateX(-${this.currentIndex * 100}%)`;
    }

    prev() {
        this.currentIndex = Math.max(this.currentIndex - 1, 0);
        this.updateSlidePosition();
    }

    next() {
        this.currentIndex = Math.min(this.currentIndex + 1, this.slides.length - 1);
        this.updateSlidePosition();
    }
}

// Floating Elements Animation
class FloatingElements {
    constructor(canvas) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.particles = [];
        this.init();
    }

    init() {
        this.resize();
        window.addEventListener('resize', () => this.resize());
        this.createElements();
        this.animate();
    }

    resize() {
        this.canvas.width = this.canvas.offsetWidth;
        this.canvas.height = this.canvas.offsetHeight;
    }

    createElements() {
        const shapes = ['circle', 'square', 'triangle'];
        const elementCount = 20;

        for (let i = 0; i < elementCount; i++) {
            this.particles.push({
                x: Math.random() * this.canvas.width,
                y: Math.random() * this.canvas.height,
                speed: Math.random() * 1 - 0.5,
                radius: Math.random() * 20 + 10,
                shape: shapes[Math.floor(Math.random() * shapes.length)],
                rotation: 0,
                rotationSpeed: (Math.random() - 0.5) * 0.02
            });
        }
    }

    drawShape(element) {
        this.ctx.save();
        this.ctx.translate(element.x, element.y);
        this.ctx.rotate(element.rotation);
        this.ctx.fillStyle = 'rgba(255, 255, 255, 0.1)';

        switch (element.shape) {
            case 'circle':
                this.ctx.beginPath();
                this.ctx.arc(0, 0, element.radius / 2, 0, Math.PI * 2);
                this.ctx.fill();
                break;
            case 'square':
                this.ctx.fillRect(-element.radius / 2, -element.radius / 2, element.radius, element.radius);
                break;
            case 'triangle':
                this.ctx.beginPath();
                this.ctx.moveTo(-element.radius / 2, element.radius / 2);
                this.ctx.lineTo(element.radius / 2, element.radius / 2);
                this.ctx.lineTo(0, -element.radius / 2);
                this.ctx.closePath();
                this.ctx.fill();
                break;
        }
        this.ctx.restore();
    }

    animate() {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

        this.particles.forEach(element => {
            element.x += element.speed;
            element.y += element.speed;
            element.rotation += element.rotationSpeed;

            if (element.x < -element.radius) element.x = this.canvas.width + element.radius;
            if (element.x > this.canvas.width + element.radius) element.x = -element.radius;
            if (element.y < -element.radius) element.y = this.canvas.height + element.radius;
            if (element.y > this.canvas.height + element.radius) element.y = -element.radius;

            this.drawShape(element);
        });

        requestAnimationFrame(() => this.animate());
    }
}

// Initialize Dashboard Charts
class DashboardCharts {
    constructor() {
        this.metrics = [
            {
                icon: 'fi fi-rs-truck-side',
                title: 'Active Shipments',
                value: '150+',
                trend: '↑ 12% this month',
                trendClass: 'positive'
            },
            {
                icon: 'fi fi-rs-box',
                title: 'Inventory Items',
                value: '5,000+',
                trend: 'Updated live',
                trendClass: ''
            },
            {
                icon: 'fi fi-rs-users',
                title: 'Active Suppliers',
                value: '75',
                trend: '↑ 5 new this week',
                trendClass: 'positive'
            },
            {
                icon: 'fi fi-rs-chart-line-up',
                title: 'On-Time Delivery',
                value: '98.5%',
                trend: '↑ 2.5% improvement',
                trendClass: 'positive'
            }
        ];

        this.activities = [
            {
                icon: 'fi fi-rs-truck-loading',
                title: 'New Shipment Created',
                time: '10 minutes ago'
            },
            {
                icon: 'fi fi-rs-box-check',
                title: 'Inventory Updated',
                time: '1 hour ago'
            },
            {
                icon: 'fi fi-rs-handshake',
                title: 'New Supplier Onboarded',
                time: '2 hours ago'
            },
            {
                icon: 'fi fi-rs-truck-side',
                title: 'Delivery Completed',
                time: '3 hours ago'
            },
            {
                icon: 'fi fi-rs-box',
                title: 'Stock Level Alert',
                time: '4 hours ago'
            }
        ];
        
        this.currentMetricIndex = 0;
        this.currentActivityIndex = 0;
        this.metricsContainer = document.querySelector('.metrics-grid');
        this.activityContainer = document.querySelector('.activity-list');
        this.initSupplyChainChart();
        this.initDeliveryChart();
        this.initMetricRotation();
        this.initActivityRotation();
    }

    createMetricCard(metric) {
        return `
            <div class="metric-card" style="opacity: 0; transform: translateY(20px);">
                <div class="metric-icon">
                    <i class="${metric.icon}"></i>
                </div>
                <div class="metric-info">
                    <h4>${metric.title}</h4>
                    <p class="metric-value">${metric.value}</p>
                    <p class="metric-trend ${metric.trendClass}">${metric.trend}</p>
                </div>
            </div>
        `;
    }

    async showMetric(index) {
        if (!this.metricsContainer) return;
        
        // Clear existing content
        this.metricsContainer.innerHTML = this.createMetricCard(this.metrics[index]);
        
        // Get the new card
        const card = this.metricsContainer.querySelector('.metric-card');
        
        // Trigger reflow
        card.offsetHeight;
        
        // Animate in
        card.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
        card.style.opacity = '1';
        card.style.transform = 'translateY(0)';
    }

    async initMetricRotation() {
        if (!this.metricsContainer) return;
        
        // Show first metric immediately
        await this.showMetric(0);
        
        // Start rotation
        setInterval(() => {
            this.currentMetricIndex = (this.currentMetricIndex + 1) % this.metrics.length;
            this.showMetric(this.currentMetricIndex);
        }, 3000); // Switch every 3 seconds
    }

    createActivityItem(activity) {
        return `
            <div class="activity-item" style="opacity: 0; transform: translateX(-20px);">
                <i class="${activity.icon}"></i>
                <div class="activity-details">
                    <p class="activity-title">${activity.title}</p>
                    <p class="activity-time">${activity.time}</p>
                </div>
            </div>
        `;
    }

    async showActivity(index) {
        if (!this.activityContainer) return;
        
        // Create new activity item
        const newActivityHtml = this.createActivityItem(this.activities[index]);
        
        // Add the new activity to the container
        this.activityContainer.innerHTML = newActivityHtml;
        
        // Get the new activity item
        const activityItem = this.activityContainer.querySelector('.activity-item');
        
        // Trigger reflow
        activityItem.offsetHeight;
        
        // Animate in
        activityItem.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
        activityItem.style.opacity = '1';
        activityItem.style.transform = 'translateX(0)';
    }

    async initActivityRotation() {
        if (!this.activityContainer) return;
        
        // Show first activity immediately
        await this.showActivity(0);
        
        // Start rotation
        setInterval(() => {
            this.currentActivityIndex = (this.currentActivityIndex + 1) % this.activities.length;
            this.showActivity(this.currentActivityIndex);
        }, 4000); // Switch every 4 seconds (slightly offset from metrics)
    }

    initSupplyChainChart() {
        const ctx = document.getElementById('supplyChainChart');
        if (!ctx) return;

        new Chart(ctx, {
            type: 'line',
            data: {
                labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'],
                datasets: [{
                    label: 'Order Volume',
                    data: [65, 78, 90, 85, 95, 110],
                    borderColor: '#007bff',
                    tension: 0.4,
                    fill: false
                }, {
                    label: 'Delivery Efficiency',
                    data: [70, 75, 85, 88, 92, 95],
                    borderColor: '#00c853',
                    tension: 0.4,
                    fill: false
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true
                    }
                }
            }
        });
    }

    initDeliveryChart() {
        const ctx = document.getElementById('deliveryChart');
        if (!ctx) return;

        new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['On Time', 'Delayed', 'In Transit'],
                datasets: [{
                    data: [85, 5, 10],
                    backgroundColor: [
                        '#00c853',
                        '#ff3d00',
                        '#ffd600'
                    ]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom'
                    }
                }
            }
        });
    }
}

// Dashboard Sections Manager
class DashboardSections {
    constructor() {
        // Get all sections and navigation dots
        this.sections = Array.from(document.querySelectorAll('.dashboard-sections .section'));
        this.dots = Array.from(document.querySelectorAll('.nav-dots .nav-dot'));
        this.currentIndex = 0;
        this.autoRotateInterval = null;
        this.rotationPaused = false;
        this.init();
    }

    init() {
        // Ensure all sections are properly positioned initially
        this.sections.forEach((section, index) => {
            section.style.position = 'absolute';
            section.style.opacity = '0';
            section.style.visibility = 'hidden';
            section.style.transform = 'translateX(100%)';
        });

        // Show first section immediately
        this.showSection(0);

        // Add click handlers to dots
        this.dots.forEach((dot, index) => {
            dot.addEventListener('click', () => {
                this.showSection(index);
                this.resetAutoRotate();
            });
        });

        // Start auto-rotation
        this.startAutoRotate();

        // Pause rotation on hover
        const dashboardContainer = document.querySelector('.dashboard-sections');
        if (dashboardContainer) {
            dashboardContainer.addEventListener('mouseenter', () => {
                this.rotationPaused = true;
                this.stopAutoRotate();
            });
            dashboardContainer.addEventListener('mouseleave', () => {
                this.rotationPaused = false;
                this.startAutoRotate();
            });
        }
    }

    showSection(index) {
        // Hide all sections with transition
        this.sections.forEach((section, i) => {
            if (i === index) {
                section.style.opacity = '1';
                section.style.visibility = 'visible';
                section.style.transform = 'translateX(0)';
                section.classList.add('active');
            } else {
                section.style.opacity = '0';
                section.style.visibility = 'hidden';
                section.style.transform = 'translateX(100%)';
                section.classList.remove('active');
            }
        });

        // Update navigation dots
        this.dots.forEach((dot, i) => {
            if (i === index) {
                dot.classList.add('active');
            } else {
                dot.classList.remove('active');
            }
        });

        this.currentIndex = index;
    }

    nextSection() {
        const nextIndex = (this.currentIndex + 1) % this.sections.length;
        this.showSection(nextIndex);
    }

    startAutoRotate() {
        if (!this.rotationPaused && !this.autoRotateInterval) {
            this.autoRotateInterval = setInterval(() => this.nextSection(), 5000);
        }
    }

    stopAutoRotate() {
        if (this.autoRotateInterval) {
            clearInterval(this.autoRotateInterval);
            this.autoRotateInterval = null;
        }
    }

    resetAutoRotate() {
        this.stopAutoRotate();
        this.startAutoRotate();
    }
}

// Analytics Charts
class Analytics {
    constructor() {
        // Store chart instances
        this.charts = {
            revenue: null,
            satisfaction: null,
            region: null,
            performance: null
        };
        
        this.currentIndex = 0;
        this.autoRotateInterval = null;
        this.rotationPaused = false;
        
        // Initialize charts when analytics tab is clicked
        const analyticsTab = document.querySelector('[data-tab="tab2"]');
        if (analyticsTab) {
            analyticsTab.addEventListener('click', () => {
                this.resetCharts();
                this.initCharts();
            });
        }

        // Add hover handlers to pause rotation
        const analyticsGrid = document.querySelector('.analytics-grid');
        if (analyticsGrid) {
            analyticsGrid.addEventListener('mouseenter', () => {
                this.rotationPaused = true;
                this.stopAutoRotate();
            });
            analyticsGrid.addEventListener('mouseleave', () => {
                this.rotationPaused = false;
                this.startAutoRotate();
            });
        }
    }

    resetCharts() {
        // Destroy existing charts
        Object.values(this.charts).forEach(chart => {
            if (chart) {
                chart.destroy();
            }
        });

        // Reset chart instances
        this.charts = {
            revenue: null,
            satisfaction: null,
            region: null,
            performance: null
        };

        // Stop auto-rotation
        this.stopAutoRotate();

        // Hide all cards
        const cards = document.querySelectorAll('.analytics-card');
        cards.forEach(card => {
            card.style.opacity = '0';
            card.style.visibility = 'hidden';
            card.style.transform = 'translateX(100%)';
            card.style.transition = 'none';
            card.style.position = 'absolute';
            card.classList.remove('active');
        });
    }

    async initCharts() {
        // Initialize all charts but keep them hidden
        await this.initRevenueChart();
        await this.initSatisfactionChart();
        await this.initRegionChart();
        await this.initPerformanceChart();

        // Show the first chart
        this.showChart(0);

        // Start auto-rotation
        this.startAutoRotate();
    }

    showChart(index) {
        const cards = document.querySelectorAll('.analytics-card');
        
        cards.forEach((card, i) => {
            if (i === index) {
                card.style.position = 'relative';
                card.style.transition = 'opacity 0.5s ease, transform 0.5s ease, visibility 0.5s ease';
                card.style.opacity = '1';
                card.style.visibility = 'visible';
                card.style.transform = 'translateX(0)';
                card.classList.add('active');
            } else {
                card.style.position = 'absolute';
                card.style.transition = 'opacity 0.5s ease, transform 0.5s ease, visibility 0.5s ease';
                card.style.opacity = '0';
                card.style.visibility = 'hidden';
                card.style.transform = 'translateX(100%)';
                card.classList.remove('active');
            }
        });

        this.currentIndex = index;
    }

    nextChart() {
        const nextIndex = (this.currentIndex + 1) % 4; // 4 is the total number of charts
        this.showChart(nextIndex);
    }

    startAutoRotate() {
        if (!this.rotationPaused && !this.autoRotateInterval) {
            this.autoRotateInterval = setInterval(() => this.nextChart(), 5000);
        }
    }

    stopAutoRotate() {
        if (this.autoRotateInterval) {
            clearInterval(this.autoRotateInterval);
            this.autoRotateInterval = null;
        }
    }

    async initRevenueChart() {
        const ctx = document.getElementById('revenueChart');
        if (!ctx) return;

        this.charts.revenue = new Chart(ctx, {
            type: 'line',
            data: {
                labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'],
                datasets: [{
                    label: 'Revenue',
                    data: [30000, 35000, 42000, 48000, 52000, 58000],
                    borderColor: '#4CAF50',
                    tension: 0.4,
                    fill: true,
                    backgroundColor: 'rgba(76, 175, 80, 0.1)'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: value => '$' + value.toLocaleString()
                        }
                    }
                }
            }
        });
    }

    async initSatisfactionChart() {
        const ctx = document.getElementById('satisfactionChart');
        if (!ctx) return;

        this.charts.satisfaction = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: ['Very Satisfied', 'Satisfied', 'Neutral', 'Dissatisfied'],
                datasets: [{
                    data: [53, 30, 15, 2],
                    backgroundColor: [
                        '#4CAF50',
                        '#2196F3',
                        '#FFC107',
                        '#F44336'
                    ]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: value => value + '%'
                        }
                    }
                }
            }
        });
    }

    async initRegionChart() {
        const ctx = document.getElementById('regionChart');
        if (!ctx) return;

        this.charts.region = new Chart(ctx, {
            type: 'pie',
            data: {
                labels: ['North', 'South', 'East', 'West', 'Central'],
                datasets: [{
                    data: [30, 25, 20, 15, 10],
                    backgroundColor: [
                        '#2196F3',
                        '#4CAF50',
                        '#FFC107',
                        '#9C27B0',
                        '#FF5722'
                    ]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right',
                        labels: {
                            boxWidth: 12
                        }
                    }
                }
            }
        });
    }

    async initPerformanceChart() {
        const ctx = document.getElementById('performanceChart');
        if (!ctx) return;

        this.charts.performance = new Chart(ctx, {
            type: 'radar',
            data: {
                labels: ['Speed', 'Quality', 'Service', 'Value', 'Innovation'],
                datasets: [{
                    label: 'Current',
                    data: [85, 90, 88, 82, 95],
                    borderColor: '#2196F3',
                    backgroundColor: 'rgba(33, 150, 243, 0.2)'
                }, {
                    label: 'Target',
                    data: [90, 95, 90, 85, 100],
                    borderColor: '#4CAF50',
                    backgroundColor: 'rgba(76, 175, 80, 0.2)'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    r: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            stepSize: 20
                        }
                    }
                }
            }
        });
    }
}

// Reports Chart
class ReportsChart {
    constructor() {
        this.chart = null;
        // Initialize chart when reports tab is clicked
        const reportsTab = document.querySelector('[data-tab="tab3"]');
        if (reportsTab) {
            reportsTab.addEventListener('click', () => {
                // Reset and initialize the chart
                this.resetChart();
                this.initSalesSummaryChart();
            });
        }
    }

    resetChart() {
        // Destroy existing chart if it exists
        if (this.chart) {
            this.chart.destroy();
            this.chart = null;
        }
    }

    initSalesSummaryChart() {
        const ctx = document.getElementById('salesSummaryChart');
        if (!ctx) return;

        // Create new chart instance
        this.chart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'],
                datasets: [{
                    label: 'Sales',
                    data: [65000, 72000, 68000, 78000, 85000, 82000],
                    backgroundColor: '#4CAF50',
                    borderRadius: 5
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: value => '$' + value.toLocaleString()
                        }
                    }
                },
                animation: {
                    duration: 1000,
                    easing: 'easeInOutQuart'
                }
            }
        });
    }
}

// Initialize everything when the DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    // Initialize theme switcher
    new ThemeSwitcher();

    // Initialize hero particle animation
    new HeroParticle();

    // Initialize tabs
    const demoContainer = document.querySelector('.demo-container');
    if (demoContainer) new TabManager(demoContainer);

    // Initialize carousel
    const carousel = document.querySelector('.testimonials-carousel');
    if (carousel) new Carousel(carousel);

    // Initialize floating elements
    const ctaCanvas = document.getElementById('ctaCanvas');
    if (ctaCanvas) new FloatingElements(ctaCanvas);

    // Initialize dashboard charts and metrics
    const dashboardCharts = new DashboardCharts();

    // Initialize dashboard sections
    new DashboardSections();

    // Initialize charts if they exist
    const supplyChainChart = document.getElementById('supplyChainChart');
    const deliveryChart = document.getElementById('deliveryChart');

    if (supplyChainChart instanceof HTMLCanvasElement) {
        try {
            const ctx = supplyChainChart.getContext('2d');
            dashboardCharts.initSupplyChainChart();
        } catch (error) {
            console.error('Error initializing supply chain chart:', error);
        }
    }

    if (deliveryChart instanceof HTMLCanvasElement) {
        try {
            const ctx = deliveryChart.getContext('2d');
            dashboardCharts.initDeliveryChart();
        } catch (error) {
            console.error('Error initializing delivery chart:', error);
        }
    }

    // Add scroll animations
    const animatedElements = document.querySelectorAll('.feature-card, .testimonial-card');
    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.style.opacity = '1';
                    entry.target.style.transform = 'translateY(0)';
                }
            });
        },
        { threshold: 0.1 }
    );

    animatedElements.forEach(element => {
        element.style.opacity = '0';
        element.style.transform = 'translateY(20px)';
        element.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
        observer.observe(element);
    });

    // Initialize analytics
    new Analytics();

    // Initialize reports
    new ReportsChart();
}); 