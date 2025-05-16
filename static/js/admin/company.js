// static>js>admin>branches.js

/**
 * @method companyfileValidation
 * @description Validates and previews the company logo file
 * @param {object} input - The file input element
 * @returns {boolean}
 */
function companyfileValidation(input) {
    const file = input.files[0];
    const imageDisplay = input.closest('.company-img-container').querySelector('.image-display');
    
    // Validation constants
    const MAX_FILE_SIZE = 2 * 1024 * 1024; // 2MB
    const ALLOWED_TYPES = ['image/png', 'image/jpeg'];    // Only PNG and JPG allowed
    const MIN_WIDTH = 130;  // Minimum width
    const MIN_HEIGHT = 45;  // Minimum height
    const MAX_WIDTH = 420;  // Maximum width
    const MAX_HEIGHT = 130; // Maximum height
    const IDEAL_DIMENSIONS = "138x52 to 410x123"; // For error messages

    // Basic validations
    if (!file) return false;
    
    if (!ALLOWED_TYPES.includes(file.type)) {
        showNotification('error', 'Please upload a PNG or JPG image file only');
        input.value = '';
        return false;
    }

    if (file.size > MAX_FILE_SIZE) {
        showNotification('error', 'Image size should be less than 2MB');
        input.value = '';
        return false;
    }

    // Image dimension validation
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);

    img.onload = function() {
        URL.revokeObjectURL(objectUrl);
        
        if (img.width < MIN_WIDTH || img.height < MIN_HEIGHT) {
            showNotification('error', 
                `Logo dimensions too small. Minimum size is ${MIN_WIDTH}x${MIN_HEIGHT} pixels. ` +
                `Ideal dimensions are ${IDEAL_DIMENSIONS} pixels`);
            input.value = '';
            return false;
        }

        if (img.width > MAX_WIDTH || img.height > MAX_HEIGHT) {
            showNotification('error', 
                `Logo dimensions too large. Maximum size is ${MAX_WIDTH}x${MAX_HEIGHT} pixels. ` +
                `Ideal dimensions are ${IDEAL_DIMENSIONS} pixels`);
            input.value = '';
            return false;
        }

        // If validation passes, show preview
        const reader = new FileReader();
        reader.onload = function(e) {
            imageDisplay.innerHTML = `
                <img src="${e.target.result}" alt="Preview">
                <div class="image-info">
                    <small>${img.width}x${img.height}px, ${(file.size / 1024).toFixed(1)}KB</small>
                    <br>
                    <small class="text-muted">Ideal dimensions: ${IDEAL_DIMENSIONS}px</small>
                </div>
            `;
        };
        reader.readAsDataURL(file);
    };

    img.src = objectUrl;
    return true;
}

/**
 * @method editProfile
 * @description Updates the company logo
 * @param {object} el - The button element that was clicked
 * @returns {void}
 */
function editProfile(el) {
    const initial_el_text = $(el).text();
    const logoInput = document.getElementById('company_logo_upload');
    
    if (!logoInput.files[0]) {
        showNotification('error', 'Please select a logo image first');
        return;
    }

    const formData = new FormData();
    formData.append('company_logo', logoInput.files[0]);

    $(el).text('Updating...').prop('disabled', true).addClass('disabled');

    $.ajax({
        url: '/api/company/profile',
        method: 'PUT',
        data: formData,
        processData: false,
        contentType: false,
        success: (response) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            if (response.success) {
                showNotification('success', response.message || 'Company logo updated successfully');
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                showNotification('error', response.error || 'Failed to update company logo');
            }
        },
        error: (err) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            showNotification('error', 'Failed to update company logo');
        }
    });
}

/**
 * @method editCompanyDetails
 * @description Updates the company details
 * @param {object} el - The button element that was clicked
 * @returns {void}
 */
function editCompanyDetails(el) {
    const initial_el_text = $(el).text();
    const form = $(el).closest('form');
    
    // Get form data
    const name = form.find('#name').val();
    const initials = form.find('#initials').val();
    const motto = form.find('#motto').val();
    const description = form.find('#description').val();
    const email = form.find('#email').val();
    const phone = form.find('#phone').val();
    const address = form.find('#address').val();
    const manager_name = form.find('#manager_name').val();
    const manager_email = form.find('#manager_email').val();
    const manager_phone = form.find('#manager_phone').val();

    // Basic validation
    if (!name || !initials) {
        showNotification('error', 'Company name and initials are required');
        return;
    }

    const formData = new FormData();
    formData.append('name', name);
    formData.append('initials', initials);
    formData.append('motto', motto);
    formData.append('description', description);
    formData.append('email', email);
    formData.append('phone', phone);
    formData.append('address', address);
    formData.append('manager_name', manager_name);
    formData.append('manager_email', manager_email);
    formData.append('manager_phone', manager_phone);

    $(el).text('Updating...').prop('disabled', true).addClass('disabled');

    $.ajax({
        url: '/api/company/details',
        method: 'PUT',
        data: formData,
        processData: false,
        contentType: false,
        success: (response) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            if (response.success) {
                showNotification('success', 'Company details updated successfully');
                // Update company name in the profile section
                $('.company-name').text(name);
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                showNotification('error', response.error || 'Failed to update company details');
            }
        },
        error: (err) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            showNotification('error', 'Failed to update company details');
        }
    });
}

function faviconValidation(input) {
    const file = input.files[0];
    const imageDisplay = input.closest('.favicon-container').querySelector('.image-display');
    
    // Validation constants
    const MAX_FILE_SIZE = 100 * 1024; // 100KB
    const ALLOWED_TYPES = ['image/x-icon', 'image/vnd.microsoft.icon'];
    
    // Basic validations
    if (!file) return false;
    
    if (!ALLOWED_TYPES.includes(file.type)) {
        showNotification('error', 'Please upload an ICO file only');
        input.value = '';
        return false;
    }

    if (file.size > MAX_FILE_SIZE) {
        showNotification('error', 'Favicon size should be less than 100KB');
        input.value = '';
        return false;
    }

    // Show preview
    const reader = new FileReader();
    reader.onload = function(e) {
        imageDisplay.innerHTML = `
            <img src="${e.target.result}" alt="Favicon Preview">
            <div class="image-info">
                <small>${(file.size / 1024).toFixed(1)}KB</small>
            </div>
        `;
    };
    reader.readAsDataURL(file);
    return true;
}

function updateFavicon(el) {
    const initial_el_text = $(el).text();
    const faviconInput = document.getElementById('favicon_upload');
    
    if (!faviconInput.files[0]) {
        showNotification('error', 'Please select a favicon file first');
        return;
    }

    const formData = new FormData();
    formData.append('favicon', faviconInput.files[0]);

    $(el).text('Updating...').prop('disabled', true).addClass('disabled');

    $.ajax({
        url: '/api/company/favicon',
        method: 'PUT',
        data: formData,
        processData: false,
        contentType: false,
        success: (response) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            if (response.success) {
                showNotification('success', 'Favicon updated successfully');
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                showNotification('error', response.error || 'Failed to update favicon');
            }
        },
        error: (err) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            showNotification('error', 'Failed to update favicon');
        }
    });
}

