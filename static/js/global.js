const allocationTypes = {
  "membership fee": 0,
  "cash collateral": 1,
  "loan insurance fee": 2,
  "loan processing fee": 3,
  "loan installment": 4,
  penalty: 5,
  "default recovery fee": 6,
  "loan principal": 7,
  "pay loan": 8,
  "other charges": 9,
  "pre-disbursement-charges": 15,
};

// const direct_payment_mode = {
//   'mpesa': 0,
//   'mpesa paybill': 1,
//   'bank': 2,
//   'cash': 3
// }

/**
 * @method getKeyByValue
 * @description Gets the key of an object by its value
 * @param {Object} obj - The object to check
 * @param {String} value - The value to find its key
 * @returns {String} The key of the object
 */
const getKeyByValue = (object, value) => {
  return Object.keys(object).find((key) => object[key] === value);
};

/**
 * @method capitalize
 * @description Capitalizes the first letter of a string after a space
 * @param {String} str - The string to capitalize
 * @returns {String} - The capitalized string
 */
const capitalize = (str) => {
  const str_lower = str.toLowerCase();
  return str_lower.replace(/\w\S*/g, (w) =>
    w.replace(/^\w/, (c) => c.toUpperCase())
  );
};

/**
 * @method subtractYears
 * @description Subtracts years from a date object
 * @param {Date} date The date to subtract from
 * @param {Number} numOfYears The number of years to subtract
 * @returns {Date}
 */
const subtractYears = (numOfYears, date = new Date()) => {
  const dateCopy = new Date(date.getTime());

  dateCopy.setFullYear(dateCopy.getFullYear() - numOfYears);

  return dateCopy;
};

const date_config = {
  dateFormat: "d/m/Y",
  // minDate: "today",
  maxDate: new Date().fp_incr?.(30), // 14 days from now
  // "disable": [
  //   function (date) {
  //     return (date.getDay() === 0 || date.getDay() === 6);
  //   }
  // ],
};

$("#date-picker input").flatpickr?.(date_config);

// date picker for max day today
const date_config_max_today = {
  dateFormat: "d/m/Y",
  maxDate: "today",
};

$("#date-picker-max-today input, .date-picker-max-today input").flatpickr?.(
  date_config_max_today
);

// date picker min today
const date_config_min_today = {
  dateFormat: "d/m/Y",
  minDate: "today",
};

$("#date-picker-min-today input, .date-picker-min-today input").flatpickr?.(
  date_config_min_today
);

// Time picker
const time_config = {
  enableTime: true,
  noCalendar: true,
  dateFormat: "H:i",
  // minTime: "09:00",
  // maxTime: "21:00",
};

$("#time-picker input").flatpickr?.(time_config);

/**
 * @method displayResultsSection
 * @description Displays the results section div below the search button
 * @param {Element} el search field input element
 * @returns {void}
 */
const displayResultsSection = (el) => {
  const parent = el.parentNode;
  const resultsSection = parent.querySelector(".search-results");
  resultsSection.classList.toggle("hidden");
};

$(".search-input")
  .focusin(function () {
    displayResultsSection(this);
  })
  .focusout(function () {
    displayResultsSection(this);
  });

/**
 * @method toggleModalVisibility
 * @description Toggles the visibility of the modal
 * @param {String} id the id of the modal to toggle
 * @returns {void}
 */
const toggleModalVisibility = (id) => {
  // console.log('Toggle called for:', id);
  const modal = document.getElementById(id);
  // console.log('Modal found:', modal !== null);
  // console.log('Modal current classes:', modal.className);
  
  if (modal.classList.contains('modal-hidden')) {
    modal.classList.remove('modal-hidden');
  } else {
    modal.classList.add('modal-hidden');
  }
  
  console.log('Modal classes after toggle:', modal.className);
};

/**
 * @method filterBy
 * @description Filters the results by the selected filter
 * @param {Element} thisElement the current element being clicked
 * @param {String} filter the string id of the filter to apply, the id belongs to the input
 * @returns {void}
 */
const filterBy = (thisElement, filter) => {
  // add active class to this clicked element
  $(thisElement).addClass("active");
  // remove active class from other elements
  $(thisElement).siblings().removeClass("active");

  const filter_elem = $(`#${filter}`);
  filter_elem.removeClass("hide");
  // disable others in the parent class
  filter_elem.siblings().addClass("hide");
};

// Date nav horizontal bar buttons

// loop all children and attach event listeners
$(".date-nav")
  .children()
  .each(function () {
    // not first child
    if ($(this).index() !== 0) {
      $(this).on("click", function () {
        $(this).siblings().removeClass("active");
        // Add active class to this clicked element
        $(this).addClass("active");
      });
    }
  });

/**
 * @method toggleCloseNotification
 * @description Toggles the close notification
 * @returns {void}
 */
const toggleCloseNotification = () => {
  const notification = $("#notification");
  notification.addClass("hidden");
  setTimeout(() => {
    notification.removeClass("success").removeClass("error");
  }, 1000);
};

let timeOutForNotification = null;
/**
 * @method showNotification
 * @description Show notification with error or success message
 * @param {string} notificationClass - type of class for the notification
 * @param {string} message - message to be shown
 * @param {number} time_in_sec - time in seconds to show the notification
 * @returns {void}
 */
const showNotification = (notificationClass, message, time_in_sec = 10) => {
  const notification = $("#notification");
  notification.removeClass("hidden").addClass(notificationClass);
  const p = $("#notification .notification-content-text p").first();
  p.text(message);
  // wait for 10 seconds and then hide the notification
  if (timeOutForNotification !== null) {
    clearTimeout(timeOutForNotification);
  }
  timeOutForNotification = setTimeout(() => {
    notification.addClass("hidden");
    setTimeout(() => {
      notification.removeClass(notificationClass);
      p.text("");
    }, 100);
  }, time_in_sec * 1000);
};

/**
 * @method validData
 * @description Validates the data in the form
 * @param {Array} data - The data in the form
 * @param {Object} form - The form
 * @returns {Boolean} True if no errors found otherwise false
 */
const validData = (data, form, data_not_to_check = []) => {
  let isValid = true;
  data.forEach((element) => {
    const input = form.find(`[name="${element.name}"]`);
    const error_text = input.parent().find(".error-txt");

    if (!error_text.hasClass("hide")) {
      error_text.addClass("hide");
    }
    //handle one parent up for text error input
    const error_text_parent_up = input.parent().parent().find(".error-txt");
    if (!error_text && !error_text_parent_up.hasClass("hide")) {
      error_text_parent_up.addClass("hide");
    }
    input.removeClass("input-error");
    if (
      !data_not_to_check.includes(element.name) &&
      element.value.trim() === ""
    ) {
      input.addClass("input-error");

      // get parent element
      error_text.removeClass("hide").text("This field is required");

      if (!error_text) {
        error_text_parent_up.removeClass("hide").text("This field is required");
      }
      isValid = false;
    }

    if (
      (element.name === "phone" ||
        element.name === "alt_phone" ||
        element.name === "guarantor_phone_no") &&
      element.value.trim().length > 0 &&
      element.value.trim().length !== 10
    ) {
      input.addClass("input-error");
      error_text
        .removeClass("hide")
        .text("Phone number must be 10 digits long");
      isValid = false;
    }
  });

  return isValid;
};

/**
 * @method objectIsEmpty
 * @description Checks if an object is empty
 * @param {Object} obj - The object to check
 * @returns {Boolean} True if empty otherwise false
 */
const objectIsEmpty = (obj) => {
  return Object.keys(obj).length === 0 && obj.constructor === Object;
};

let allocations_cache = {};


/**
 * @method reverseAllocationsKeyValue
 * @description Reverse allocations object so that keys are values and values are keys
 * @param {Object} allocations
 * @returns {Object} - The allocations object reversed
 */
const reverseAllocationsKeyValue = (allocations) => {
  const reversed = {};
  Object.keys(allocations).forEach((key) => {
    reversed[allocations[key]] = key;
  });
  return reversed;
};

/**
 * @method loggingInButton
 * @description Logging in button when clicked
 * @returns {void}
 */
const loggingInButton = (el) => {
  $(el).text("Logging in...").prop("disabled", true).addClass("disabled");
  $("#login-form").submit();
};

/**
 * @method confirmRegistration
 * @description Registering button when clicked
 * @returns {void}
 */
const confirmRegistration = (el) => {
  const register_form = $("#validate_registration");
  const new_password = register_form.find('input[name="new_password"]');
  const confirm_password = register_form.find('input[name="confirm_password"]');
  // console.log(register_form);
  // $(el).text('Logging in...').prop('disabled', true).addClass('disabled');
  new_password.removeClass("input-error");
  confirm_password.removeClass("input-error");

  if (validData(register_form.serializeArray(), register_form)) {
    const new_pass_val = new_password.val();
    const confirm_pass_val = confirm_password.val();
    // console.log(new_pass_val, confirm_pass_val);

    if (new_pass_val !== confirm_pass_val) {
      new_password.addClass("input-error");
      confirm_password.addClass("input-error");
      showNotification(
        "error",
        "New password and confirm password do not match"
      );
      return;
    }
    if (new_pass_val.length < 8) {
      new_password.addClass("input-error");
      confirm_password.addClass("input-error");
      showNotification(
        "error",
        "New password must be at least 8 characters long"
      );
      return;
    }
    const initial_text = $(el).html();
    $(el).text("Registering...").prop("disabled", true).addClass("disabled");
    const formData = new FormData(register_form[0]);

    $.ajax({
      url: "/auth/register/verify",
      type: "POST",
      data: formData,
      contentType: false,
      processData: false,
      success: (data) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        if (data.success) {
          showNotification(
            "success",
            "Registration successful. Redirecting to login page..."
          );
          setTimeout(() => {
            window.location.href = "/login";
          }, 1000);
        } else {
          showNotification("error", data.message);
        }
      },
      error: (err) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification(
          "error",
          err["responseJSON"]["error"] || "Something went wrong"
        );
      },
    });
  }
};

/**
 * @method userPasswordReset
 * @description Registering button when clicked
 * @returns {void}
 */
const userPasswordReset = (el) => {
  const register_form = $("#validate_registration");
  const new_password = register_form.find('input[name="new_password"]');
  const confirm_password = register_form.find('input[name="confirm_password"]');
  // console.log(register_form);
  // $(el).text('Logging in...').prop('disabled', true).addClass('disabled');
  new_password.removeClass("input-error");
  confirm_password.removeClass("input-error");

  if (validData(register_form.serializeArray(), register_form)) {
    const new_pass_val = new_password.val();
    const confirm_pass_val = confirm_password.val();
    // console.log(new_pass_val, confirm_pass_val);

    if (new_pass_val !== confirm_pass_val) {
      new_password.addClass("input-error");
      confirm_password.addClass("input-error");
      showNotification(
        "error",
        "New password and confirm password do not match"
      );
      return;
    }
    if (new_pass_val.length < 8) {
      new_password.addClass("input-error");
      confirm_password.addClass("input-error");
      showNotification(
        "error",
        "New password must be at least 8 characters long"
      );
      return;
    }
    const initial_text = $(el).html();
    $(el).text("Resetting...").prop("disabled", true).addClass("disabled");
    const formData = new FormData(register_form[0]);

    $.ajax({
      url: "/auth/reset/verify",
      type: "POST",
      data: formData,
      contentType: false,
      processData: false,
      success: (data) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        if (data.success) {
          showNotification(
            "success",
            "Password reset successfull. Redirecting to login page..."
          );
          setTimeout(() => {
            window.location.href = "/login";
          }, 1000);
        } else {
          showNotification("error", data.message);
        }
      },
      error: (err) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification(
          "error",
          err["responseJSON"]["error"] || "Something went wrong"
        );
      },
    });
  }
};

/**
 * @method fileValidation
 * @param {Element} e - The element that triggered the event
 * @description Validates and compresses files uploaded by the user
 * @returns {Promise<boolean>}
 */
const fileValidation = async (e) => {
  const fileInput = e;
  const filePath = fileInput.value;

  // Allowing file type
  const allowedExtensions = /(\.jpg|\.jpeg|\.png|\.gif)$/i;

  if (!allowedExtensions.exec(filePath)) {
    alert("Invalid file type");
    fileInput.value = "";
    valid_files = false;
    return false;
  }

  // // If it's a PDF, just preview without compression
  // if (filePath.toLowerCase().endsWith('.pdf')) {
  //   if (fileInput.files && fileInput.files[0]) {
  //     const reader = new FileReader();
  //     reader.onload = function (e) {
  //       $(fileInput).parent().parent().find(".image-preview").html('<div class="pdf-preview">PDF Document</div>');
  //     };
  //     reader.readAsDataURL(fileInput.files[0]);
  //     return true;
  //   }
  // }

  // For images, compress before preview
  if (fileInput.files && fileInput.files[0]) {
    const file = fileInput.files[0];
    
    // Compress image
    const compressedFile = await compressImage(file);
    
    // Replace original file with compressed version
    const dataTransfer = new DataTransfer();
    dataTransfer.items.add(compressedFile);
    fileInput.files = dataTransfer.files;

    // Preview compressed image
    const reader = new FileReader();
    reader.onload = function (e) {
      const img = `<img src="${e.target.result}" />`;
      $(fileInput).parent().parent().find(".image-preview").html(img);
    };
    reader.readAsDataURL(compressedFile);
  }
  return true;
};

/**
 * @method compressImage
 * @param {File} file - The image file to compress
 * @returns {Promise<File>} - The compressed image file
 */
const compressImage = (file) => {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = function(e) {
      const img = new Image();
      img.onload = function() {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        
        // Set target width/height (adjust as needed)
        let width = img.width;
        let height = img.height;
        const maxSize = 1024; // Max dimension

        if (width > height && width > maxSize) {
          height = height * (maxSize / width);
          width = maxSize;
        } else if (height > maxSize) {
          width = width * (maxSize / height);
          height = maxSize;
        }

        canvas.width = width;
        canvas.height = height;
        ctx.drawImage(img, 0, 0, width, height);
        
        // Convert to file with reduced quality
        canvas.toBlob((blob) => {
          resolve(new File([blob], file.name, {
            type: 'image/jpeg',
            lastModified: Date.now()
          }));
        }, 'image/jpeg', 0.6); // Adjust quality (0.6 = 60%)
      };
      img.src = e.target.result;
    };
    reader.readAsDataURL(file);
  });
};

const validEmail = (email) => {
  if (email === undefined || email === null || email === "") {
    return false;
  }
  const mailformat = /^\w+([\.-]?\w+)*@\w+([\.-]?\w+)*(\.\w{2,3})+$/;
  if (!email.match(mailformat)) {
    return false;
  }
  return true;
};

/**
 * @method numberWithCommas
 * @param {Number} num - The number to be formatted
 * @description Formats the number to have commas
 * @returns {String}
 */
const numberWithCommas = (num) => {
  return num.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
};

/**
 * @method isNumeric
 * @param {String} n - The string to be checked
 * @description Checks if the string is a number
 * @returns {Boolean}
 */
const isNumeric = (num) => {
  return !isNaN(num);
};

/**
 * @method dateFromString
 * @param {String} date - The date string to be converted to a date object
 * @description Converts a date string to a date object
 * @returns {Date}
 */
const dateFromString = (dateString) => {
  const date = new Date(Date.parse(dateString));
  const day = date.getDate();
  const month = date.getMonth() + 1;
  const year = date.getFullYear();
  return `${day}/${month}/${year}`;
};

/**
 * @method compareDateStrings
 * @param {String} date1 - The first date string to be compared
 * @param {String} date2 - The second date string to be compared
 * @description Compares two date strings
 */
const compareDateStrings = (dateString1, dateString2, comparison) => {
  const date1 = new Date(Date.parse(dateString1)).getTime();
  const date2 = new Date(Date.parse(dateString2)).getTime();
  let comparisonResult = false;

  switch (comparison) {
    case "lt":
      comparisonResult = date1 <= date2;
      break;
    case "gt":
      comparisonResult = (date1) => date2;
      break;
    case "eq":
      comparisonResult = date1 === date2;
    default:
      break;
  }
  return comparisonResult;
};

/**
 * @method dateBetweenRange
 * @description Checks if a date is between two dates
 * @param {String} date - The date to be checked
 */
const dateBetweenRange = (dateString, startDate, endDate) => {
  if (dateString === "") {
    return false;
  }
  const date = new Date(Date.parse(dateString));
  // set date hours and minutes to 0
  date.setHours(0, 0, 0, 0);
  if (startDate === endDate) {
    startDate = startDate.split("/").reverse().join("-");
    const start = new Date(Date.parse(startDate));
    start.setHours(0, 0, 0, 0);
    return date.getTime() === start.getTime();
  } else if (endDate === "") {
    startDate = startDate.split("/").reverse().join("-");
    const start = new Date(Date.parse(startDate));
    start.setHours(0, 0, 0, 0);
    return date.getTime() >= start.getTime();
  }
  startDate = startDate.split("/").reverse().join("-");
  const start = new Date(Date.parse(startDate));
  endDate = endDate.split("/").reverse().join("-");
  const end = new Date(Date.parse(endDate));
  start.setHours(0, 0, 0, 0);
  end.setHours(0, 0, 0, 0);
  return date.getTime() >= start.getTime() && date.getTime() <= end.getTime();
};

const dataCache = {};

/**
 * @method getData
 * @param {string} url - The url to get the data from the server
 * @returns {Promise} - Resolved data from the server or cached data otherwise empty array
 */
const getData = async (url) => {
  if (!(url in dataCache)) {
    const results = await fetchResults(url);
    dataCache[url] = results || [];
  }
  return dataCache[url];
};

/**
 * @method fetchResults
 * @param {string} url - The url to fetch the data from
 * @returns {Promise} - A promise that resolves to the data fetched from the url or an error
 */
const fetchResults = async (url) => {
  return new Promise((resolve, reject) => {
    $.ajax({
      url,
      type: "GET",
      success: (data) => {
        if (data.success) {
          resolve(data["payload"]);
        } else {
          reject(data.error);
        }
      },
      error: (error) => {
        reject(error["responseJSON"].error);
      },
    });
  });
};

/**
 * @method toggleSavingIndicatorOverlay
 * @description Toggles the saving indicator overlay while saving and finished saving
 * @returns {void}
 */
const toggleSavingIndicatorOverlay = () => {
  $("#save-overlay").toggleClass("hide");
};

/**
 * @method toggleOpeningFilters
 * @description Toggles the opening filters and closing
 * @returns {void}
 */
const toggleOpeningFilters = () => {
  $(".filters-drawer").toggleClass("open-filters-drawer");
  $(".semi-circle, .close-filters").toggleClass("hide");
};

/**
 * @method sendRequest
 * @description Sends an ajax request to the server
 * @param {string} url - The url to send the request to
 * @param {object} data - The data to send to the server
 * @param {string} method - The method to use for the request
 * @returns {Promise} - A promise that resolves to the data sent to the url or an error
 */
const sendRequest = (url, data, method) => {
  return new Promise((resolve, reject) => {
    $.ajax({
      url,
      type: method,
      data,
      success: (data) => {
        if (data.success) {
          resolve(data["message"], data["payload"]);
        } else {
          window.location.reload();
          reject(data.error);
        }
      },
      error: (error) => {
        const responseJson = error["responseJSON"];
        if (responseJson !== undefined) {
          reject(error["responseJSON"]["error"]);
        }
        reject(error.statusText);
      },
    });
  });
};

const cache = {};

/**
 * @method fetchData
 * @description fetches the data from the url or from the cache
 * @param {String} urlToFetch - url to fetch the data
 * @returns {Promise}
 */
const fetchData = async (urlToFetch) => {
  const existing_urls = Object.keys(cache);
  if (existing_urls.includes(urlToFetch)) {
    return { success: true, data: cache[urlToFetch] };
  }

  try {
    let response = await fetch(urlToFetch);
    if (response.redirected === true) {
      handleLogoutRedirect();
    }
    let json = await response.json();
    cache[urlToFetch] = json;
    // setCache({ ...cache, [urlToFetch]: json });
    return { success: true, data: json };
  } catch (error) {
    showNotification("error", error.message);
    return { success: false };
  }
};

/**
 * @method fetchGetData
 * @description fetches the data from the url - (GET request no cache)
 * @param {String} urlToFetch - url to fetch the data
 * @returns {Promise}
 */
const fetchGetData = async (urlToFetch) => {
  // These route carries different data most of the time therefore should not be cached

  // const existing_urls = Object.keys(cache);
  // if (existing_urls.includes(urlToFetch)) {
  //   return { success: true, data: cache[urlToFetch] };
  // }

  try {
    let response = await fetch(urlToFetch);
    if (response.redirected === true) {
      handleLogoutRedirect();
    }
    let json = await response.json();
    cache[urlToFetch] = json;
    // setCache({ ...cache, [urlToFetch]: json });
    return { success: true, data: json };
  } catch (error) {
    showNotification("error", error.message);
    return { success: false };
  }
};

/**
 * @method fetchPostData
 * @description fetches the data from the url - (POST request no cache)
 * @param {String} urlToFetch - url to fetch the data
 * @param {Object} fetch_with_filters_obj - filters object to send to flask
 * @returns {Promise}
 */
const fetchPostData = async (urlToFetch, fetch_with_filters_obj) => {
  // These route carries different data most of the time therefore should not be cached

  // const existing_urls = Object.keys(cache);
  // if (existing_urls.includes(urlToFetch)) {
  //   return { success: true, data: cache[urlToFetch] };
  // }

  // to flask obj
  const options = {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(fetch_with_filters_obj),
  };

  try {
    let response = await fetch(urlToFetch, options);
    if (response.redirected === true) {
      handleLogoutRedirect();
    }
    let json = await response.json();
    cache[urlToFetch] = json;
    // setCache({ ...cache, [urlToFetch]: json });
    return { success: true, data: json };
  } catch (error) {
    showNotification("error", error.message);
    return { success: false };
  }
};

// Handle react redirecting
const handleLogoutRedirect = () => {
  window.location.href = "/";
};

/**
 * @method objectsHaveSameData
 * @description checks if two objects have the same data
 * @param {Object} obj1 to check data
 * @param {Object} obj2  to check data
 * @returns true if the objects have the same data otherwise false
 */
const objectsHaveSameData = (obj1, obj2) => {
  const obj1Length = Object.keys(obj1).length;
  const obj2Length = Object.keys(obj2).length;

  if (obj1Length === obj2Length) {
    return Object.keys(obj1).every(
      (key) => obj2.hasOwnProperty(key) && obj2[key] === obj1[key]
    );
  }
  return false;
};

// FORGOT PASSWORD

/**
 * @method forgotUserPassword
 * @description Reset user password via forgot password
 * @param {object} el - The element that triggered the event
 * @returns {void}
 */

const forgotUserPassword = (el) => {
  const forgot_password_form = $("#forgot_password");

  if (validData(forgot_password_form.serializeArray(), forgot_password_form)) {
    const initial_button_text = $(el).html();
    $(el).html("Sending...").prop("disabled", true).addClass("disabled");
    toggleSavingIndicatorOverlay();
    const formData = new FormData(forgot_password_form[0]);

    $.ajax({
      type: "POST",
      url: "/auth/forgotpassword",
      data: formData,
      contentType: false,
      processData: false,
      success: (data) => {
        toggleSavingIndicatorOverlay();
        $(el)
          .html(initial_button_text)
          .prop("disabled", false)
          .removeClass("disabled");
        if (data.success) {
          showNotification(
            "success",
            "Password reset request sent successfully to submitted email."
          );
          setTimeout(() => {
            window.location.reload();
          }, 10000);
        } else {
          showNotification("error", data["message"]);
        }
      },
      error: (data) => {
        toggleSavingIndicatorOverlay();
        $(el)
          .html(initial_button_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification("error", data["responseJSON"]["error"]);
      },
    });
  }
};

// HANDLE INDIVIDUAL MEMBER MULTIPLE PAYMENTS

// AUTO uuid
const generateShortUUID = () => {
  const chars =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  let uuid = "";

  for (let i = 0; i < 8; i++) {
    const randomIndex = Math.floor(Math.random() * chars.length);
    uuid += chars.charAt(randomIndex);
  }

  return uuid;
};

// show hide if payment method is cash collateral

$("#direct_payment_mode").on("input", function () {
  var selectedOption = $(this).val();
  if (selectedOption && parseInt(selectedOption) === 4) {
    let collateral_amount = $("#current_cash_collateral").val();
    $("#payment_amount").val(parseFloat(collateral_amount).toFixed(2));
    $("#payment_amount").prop("disabled", true);
    $("#totalAmount").text(parseFloat(collateral_amount).toFixed(2));
    $("#totalBalance").text(parseFloat(collateral_amount).toFixed(2));
    $("#gen_ref_code").val("N/A");
    $("#gen_ref_code").prop("disabled", true);
    $("#normal_payment").show();
    $("#send_stk").hide();
  } else if (selectedOption && parseInt(selectedOption) === 1) {
    $("#payment_amount").val(0.0);
    $("#payment_amount").prop("disabled", false);
    $("#totalAmount").text(0.0);
    $("#totalBalance").text(0.0);
    $("#gen_ref_code").val("N/A");
    $("#gen_ref_code").prop("disabled", true);
    $("#send_stk").show();
    $("#normal_payment").hide();
  } else {
    $("#payment_amount").val(0.0);
    $("#payment_amount").prop("disabled", false);
    $("#totalAmount").text(0.0);
    $("#totalBalance").text(0.0);
    $("#gen_ref_code").val("");
    $("#gen_ref_code").prop("disabled", false);
    $("#normal_payment").show();
    $("#send_stk").hide();
  }
});

// Update major payment amount on change
$("#payment_amount").on("input", function () {
  updateMajorPaymentAmount();
});

const updateMajorPaymentAmount = () => {
  var paymentAmount = parseFloat($("#payment_amount").val()) || 0;
  let amount = paymentAmount.toFixed(2); // Example: format as currency with 2 decimal places
  $("#totalAmount").text(amount);
  $("#totalBalance").text(amount);
};

const calculatePaymentsTotals = () => {
  var totalPayments = 0;
  // Major payment amount
  var paymentBalAmount = parseFloat($("#payment_amount").val()) || 0;

  $(".add_many_payments_row").each(function () {
    var totalPaymentsValueAmount =
      parseFloat($(this).find(".many_payments_amount").val()) || 0;

    totalPayments += totalPaymentsValueAmount;
    paymentBalAmount -= totalPaymentsValueAmount;
  });

  $("#totalPaymentsValue").text(totalPayments.toFixed(2));
  $("#totalBalance").text(paymentBalAmount.toFixed(2));
};

/**
 * @method addNewPaymentsRow
 * @description adds a new individual payment
 * @returns {void}
 */
const addNewPaymentsRow = () => {
  var newRow = $(".add_many_payments_row:first").clone();
  newRow.find("input").val("");
  $("#add_many_payments").append(newRow);
  calculatePaymentsTotals();
};

$("#add_many_payments").on("input", ".many_payments_amount", () => {
  calculatePaymentsTotals();
});

const removePaymentRow = (el) => {
  $(el).parent().parent().remove();
};

/**
 * @method directAddAllocations
 * @description add payments
 * @param {Element} el
 * @param {String} member_id
 */
const directAddAllocations = (
  el,
  member_id,
  phone_no,
  loan_id = null,
  paymentProcessType = null
) => {
  let loanid =
    isNaN(parseInt(loan_id)) || loan_id === "" ? null : parseInt(loan_id);
  const form = $("#add_many_payments_form");
  const data = form.serializeArray();
  let membershipFeeTotal = 0;
  let cashCollateralTotal = 0;
  let loanProcessingFeeTotal = 0;
  let penaltyTotal = 0;
  let payLoanTrack = 0;
  let otherChargesTotal = 0;
  let preDisbursementChargesTotal = 0;
  let has_errors = false;
  // deductions
  const many_payments_container = $("#add_many_payments");
  const paymentsitems = many_payments_container.children();

  paymentsitems.each((index, element) => {
    const allocation_type_input = $(element).find("select")[0];
    const many_payments_amount_input = $(element).find("input")[0];
    const allocation_type_input_error = $(allocation_type_input)
      .parent()
      .find(".error-txt");
    const many_payments_amount_input_error = $(many_payments_amount_input)
      .parent()
      .find(".error-txt");

    $(allocation_type_input).removeClass("input-error");
    $(many_payments_amount_input).removeClass("input-error");

    $(allocation_type_input_error).addClass("hide");
    $(many_payments_amount_input_error).addClass("hide");

    if (
      $(allocation_type_input).val().trim() !== "" &&
      $(many_payments_amount_input).val().trim() === ""
    ) {
      $(many_payments_amount_input).addClass("input-error");
      $(many_payments_amount_input_error).removeClass("hide");
      $(many_payments_amount_input_error).text("Please enter details");
      has_errors = true;
    } else if (
      $(many_payments_amount_input).val().trim() !== "" &&
      $(allocation_type_input).val().trim() === ""
    ) {
      $(allocation_type_input).addClass("input-error");
      $(allocation_type_input_error).removeClass("hide");
      $(allocation_type_input_error).text("Please enter details");
      has_errors = true;
    } else {
      if (
        $(allocation_type_input).val().trim() !== "" &&
        $(many_payments_amount_input).val().trim() !== ""
      ) {
        // "0" membership fee
        if (parseInt($(allocation_type_input).val()) === 0) {
          membershipFeeTotal += parseFloat($(many_payments_amount_input).val());
        }
        // "1" cash collateral & excess balance
        if (parseInt($(allocation_type_input).val()) === 1) {
          cashCollateralTotal += parseFloat(
            $(many_payments_amount_input).val()
          );
        }
        // "3" loan processing fee
        if (parseInt($(allocation_type_input).val()) === 3) {
          loanProcessingFeeTotal += parseFloat(
            $(many_payments_amount_input).val()
          );
        }
        // // "5" penalty
        // if (parseInt($(allocation_type_input).val()) === 5) {
        //   penaltyTotal += parseFloat($(many_payments_amount_input).val());
        // }
        // "8" pay loan
        if (parseInt($(allocation_type_input).val()) === 8) {
          payLoanTrack += parseFloat($(many_payments_amount_input).val());
        }
        // "9" other charges
        if (parseInt($(allocation_type_input).val()) === 9) {
          otherChargesTotal += parseFloat($(many_payments_amount_input).val());
        }
        // "15" pre-disbursement charges
        if (parseInt($(allocation_type_input).val()) === 15) {
          preDisbursementChargesTotal += parseFloat($(many_payments_amount_input).val());
        }
        
      }
    }
  });
  // errs
  if (has_errors) {
    return;
  }
  // payment amount
  let bal_has_errors = false;
  // "4" for payment mode collateral
  let paymentAmount = parseFloat(
    form.find("input[name='payment_amount']").val()
  );
  let direct_payment_mode = parseFloat(
    form.find("select[name='direct_payment_mode']").val()
  );
  let paymentAmountBal =
    direct_payment_mode && parseInt(direct_payment_mode) === 4
      ? 0
      : paymentAmount -
        (membershipFeeTotal +
          cashCollateralTotal +
          loanProcessingFeeTotal +
          penaltyTotal +
          payLoanTrack +
          otherChargesTotal +
          preDisbursementChargesTotal);
  const pay_input_error = $(form.find("input[name='payment_amount']")[0])
    .parent()
    .find(".error-txt")[0];

  if (paymentAmountBal < 0) {
    pay_input_error.style.display = "block";
    pay_input_error.innerText = "Amount is less than allocated";
    bal_has_errors = true;
  } else {
    pay_input_error.style.display = "none";
    bal_has_errors = false;
  }
  // loan overpayments
  let payLoanTotal = 0; // repayable, procssing, other charges, penalties etc (to sub charges etc in flask)
  let loanAmountDueToday = parseFloat(
    form.find("input[name='loan_amount_due_today']").val()
  );

  // if (direct_payment_mode && parseInt(direct_payment_mode) !== 4) {
  if (payLoanTrack > loanAmountDueToday) {
    paymentAmountBal += payLoanTrack - loanAmountDueToday;
    payLoanTotal = loanAmountDueToday;
  } else {
    payLoanTotal = payLoanTrack;
  }
  // ref code
  let autoGenTransctCode = `COMPANY NAME-${generateShortUUID().toUpperCase()}`;
  let gen_ref_code =
    parseInt(direct_payment_mode) === 4 || paymentProcessType === "stk-yes"
      ? autoGenTransctCode.toUpperCase()
      : form.find("input[name='gen_ref_code']").val();
  let oldValidateArray = [
    "many_payments_amount",
    "allocation_type",
    "current_cash_collateral",
    "loan_amount_due_today",
    "membership_fee_limit",
    "procesing_fee_limit",
    "other_charges_limit",
  ];
  let validateArr =
    parseInt(direct_payment_mode) === 4 || paymentProcessType === "stk-yes"
      ? $.merge(["gen_ref_code"], oldValidateArray)
      : oldValidateArray;
  // bal
  let cashCollateralTotalPlusBal =
    direct_payment_mode && parseInt(direct_payment_mode) === 4
      ? cashCollateralTotal
      : paymentAmountBal + cashCollateralTotal;
  let subCollIfMethIsColl =
    direct_payment_mode && parseInt(direct_payment_mode) === 4
      ? membershipFeeTotal +
        loanProcessingFeeTotal +
        penaltyTotal +
        otherChargesTotal +
        preDisbursementChargesTotal +
        payLoanTotal +
        cashCollateralTotalPlusBal
      : 0;

  if (validData(data, form, validateArr) && !has_errors && !bal_has_errors) {
    data.push(
      {
        name: "im_phone_no",
        value: phone_no,
      },
      {
        name: "direct_ref_no",
        value: gen_ref_code,
      },
      {
        name: "loan_id",
        value: loanid,
      },
      // "0" membership fee
      {
        name: "0",
        value: membershipFeeTotal,
      },
      // "1" cash collateral & excess balance
      {
        name: "1",
        value: cashCollateralTotalPlusBal,
      },
      // "3" loan processing fee
      {
        name: "3",
        value: loanProcessingFeeTotal,
      },
      // // "5" penalty
      // {
      //   name: '5',
      //   value: penaltyTotal
      // },
      // "8" pay loan
      {
        name: "8",
        value: payLoanTotal,
      },
      // "9" other charges
      {
        name: "9",
        value: otherChargesTotal,
      },
      {
        name: "15",
        value: preDisbursementChargesTotal,
      },
      // collateral amount to subtract
      {
        name: "sub_collateral_if_method_is_collateral",
        value: subCollIfMethIsColl,
      }
    );

    const initial_text = $(el).html();
    $(el)
      .text("Adding payment ...")
      .prop("disabled", true)
      .addClass("disabled");

    const url =
      paymentProcessType === "stk-yes"
        ? `/api/payments/${member_id}/individual_stk_push/resolve`
        : `/api/allocations/directadd/addmanypayments/${member_id}`;

    sendRequest(url, data, "POST")
      .then((message) => {
        showNotification("success", message, 10);
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        setTimeout(() => window.location.reload(), 1000);
      })
      .catch((message) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification("error", message, 10);
      });
  }
};
// END OF MULTIPLE PAYMENTS PROCESSING OR INDIVIDUAL MEMBERS


// IMAGE SOURCE DIALOG

function showImageSourceDialog(event, inputId) {
    event.preventDefault();
    const dialog = document.getElementById('imageSourceDialog');
    const button = event.target;
    const buttonRect = button.getBoundingClientRect();
    const windowWidth = window.innerWidth;
    
    // Store the target input ID
    dialog.dataset.targetInput = inputId;
    
    dialog.style.display = 'block';
    
    // Calculate position
    const dialogRect = dialog.getBoundingClientRect();
    let left = buttonRect.left;
    let top = buttonRect.bottom + window.scrollY + 5;
    
    // Check if dialog would go off the right edge of the screen
    if (left + dialogRect.width > windowWidth) {
        left = windowWidth - dialogRect.width - 10;
    }
    
    // Check if dialog would go off the left edge of the screen
    if (left < 0) {
        left = 10;
    }
    
    dialog.style.top = `${top}px`;
    dialog.style.left = `${left}px`;
    
    // Close dialog when clicking outside
    document.addEventListener('click', function closeDialog(e) {
        if (!dialog.contains(e.target) && e.target !== button) {
            dialog.style.display = 'none';
            document.removeEventListener('click', closeDialog);
        }
    });
}

function handleImageSource(source) {
    const dialog = document.getElementById('imageSourceDialog');
    const inputId = dialog.dataset.targetInput;
    const input = document.getElementById(inputId);
    
    if (source === 'camera') {
        input.setAttribute('capture', 'environment');
    } else {
        input.removeAttribute('capture');
    }
    input.click();
    dialog.style.display = 'none';
}



let closeDialogHandler = null;

function showVideoSourceDialog(event, inputId) {
  event.preventDefault();
  const dialog = document.getElementById('videoSourceDialog');
  const button = event.target;

  // Store which input should receive the file
  dialog.dataset.targetInput = inputId;

  // Position the dropdown under the button
  const buttonRect = button.getBoundingClientRect();
  const dialogRect = dialog.getBoundingClientRect();
  const top = button.offsetTop + button.offsetHeight + 5;
  const left = button.offsetLeft;

  dialog.style.top = `${top}px`;
  dialog.style.left = `${left}px`;
  dialog.classList.remove('hidden');

  // Click outside to close
  function outsideClick(e) {
    if (!dialog.contains(e.target) && e.target !== button) {
      dialog.classList.add('hidden');
      document.removeEventListener('click', outsideClick);
    }
  }

  setTimeout(() => {
    document.addEventListener('click', outsideClick);
  }, 0);
}

function triggerVideoInput() {
  const dialog = document.getElementById('VideoSourceDialog');
  const inputId = dialog.dataset.targetInput;
  const input = document.getElementById(inputId);
  input.removeAttribute('capture');
  input.click();
  dialog.classList.add('hidden');
}

// function triggerVideoRecording() {
//   const dialog = document.getElementById('VideoSourceDialog');
//   const inputId = dialog.dataset.targetInput;
//   const input = document.getElementById(inputId);
//   input.setAttribute('capture', 'environment');
//   input.click();
//   dialog.classList.add('hidden');
// }

function handleVideoPreview(input) {
  const previewContainer = input.closest('div').querySelector('.video-preview');
  previewContainer.innerHTML = '';

  const file = input.files[0];
  if (file && file.type.startsWith('video/')) {
    const video = document.createElement('video');
    video.controls = true;
    video.src = URL.createObjectURL(file);
    previewContainer.appendChild(video);
  } else {
    previewContainer.textContent = 'Invalid video file';
  }
}
