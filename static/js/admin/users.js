const createUserGroup = (el) => {
  const form = $('#new-user-group-form');
  const data = form.serializeArray();
  const name_input = form.find('input[name="new-user-group-name"]');
  const name = name_input.val();
  const initials_input = form.find('input[name="new-user-group-initials"]');
  const initials = initials_input.val();
  const initial_button_text = $(el).html();

  if (!validData(data, form)) {
    return;
  }

  name_input.removeClass('input-error');
  initials_input.removeClass('input-error');

  if (name.length <= 4) {
    name_input.addClass('input-error');
    showNotification('error', 'The name must be at least 5 characters long.');
    return;
  }

  if (initials.length < 2 || initials.length > 3) {
    initials_input.addClass('input-error');
    showNotification('error', 'The initials must be 2 characters long.');
    return;
  }

  const data_to_send = {
    name,
    initials,
  };

  $(el).html('Creating...').prop('disabled', true).addClass('disabled');
  $.ajax({
    type: 'POST',
    url: '/users/user_groups/new',
    data: data_to_send,
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'User group created successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

const createUserTeam = (el) => {
  const form = $('#new-user-team-form');
  const data = form.serializeArray();
  // inputs and selects
  const name_input = form.find('input[name="new_user_team_name"]');
  const name = name_input.val();
  const branch_select = form.find('select[name="branch_id"]');
  const branch_id = branch_select.val();
  const initial_button_text = $(el).html();

  if (!validData(data, form)) {
    return;
  }

  name_input.removeClass('input-error');

  if (name.length <= 4) {
    name_input.addClass('input-error');
    showNotification('error', 'The name must be at least 5 characters long.');
    return;
  }

  const data_to_send = {
    name,
    branch_id
  };

  $(el).html('Creating...').prop('disabled', true).addClass('disabled');
  $.ajax({
    type: 'POST',
    url: '/users/teams/new',
    data: data_to_send,
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'Team created successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

let delete_id = null;

const toggleOpenDeleteModal = (el) => {
  $('#delete-user-group-confirm-modal').toggleClass('modal-hidden');
  const tr = $(el).parent().parent();
  delete_id = tr.data('user-group-id');
}


const deleteUserGroup = (el) => {
  const initial_button_text = $(el).html();

  $(el).html('Deleting...').prop('disabled', true).addClass('disabled');
  $.ajax({
    type: 'DELETE',
    url: '/users/user_groups/delete',
    data: {
      id: delete_id,
    },
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'User group deleted successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

let edit_id = null;

const openEditUserGroupModal = (el) => {
  const tr = $(el).parent().parent();
  const id = tr.data('user-group-id');
  const name = tr.data('user-group-name');
  const initials = tr.data('user-group-initials');

  const form = $('#edit-user-group-form');
  const name_input = form.find('input[name="edit-user-group-name"]');
  const initials_input = form.find('input[name="edit-user-group-initials"]');
  $('.edit-group-display-name').first().text(name);

  name_input.val(name);
  initials_input.val(initials);
  edit_id = id;

  $('#edit-user-group-modal').toggleClass('modal-hidden');
}

const editUserGroup = (el) => {
  const form = $('#edit-user-group-form');
  const data = form.serializeArray();
  const name_input = form.find('input[name="edit-user-group-name"]');
  const name = name_input.val();
  const initials_input = form.find('input[name="edit-user-group-initials"]');
  const initials = initials_input.val();

  if (!validData(data, form)) {
    return;
  }

  name_input.removeClass('input-error');
  initials_input.removeClass('input-error');

  if (name.length <= 4) {
    name_input.addClass('input-error');
    showNotification('error', 'The name must be at least 5 characters long.');
    return;
  }

  if (initials.length < 2 || initials.length > 3) {
    initials_input.addClass('input-error');
    showNotification('error', 'The initials must be 2 characters long.');
    return;
  }

  const data_to_send = {
    name,
    initials,
    id: edit_id,
  };
  const initial_button_text = $(el).html();
  $(el).html('Saving...').prop('disabled', true).addClass('disabled');

  $.ajax({
    type: 'PUT',
    url: '/users/user_groups/edit',
    data: data_to_send,
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'User group edited successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

let team_edit_id = null;

const openEditTeamModal = (el) => {
  const tr = $(el).parent().parent();
  const id = tr.data('team-id');
  const name = tr.data('team-name');
  // const branch_id = tr.data('team-branch');

  const form = $('#edit-user-team-form');
  const name_input = form.find('input[name="edit_user_team_name"]');
  // const branch_id_input = form.find('input[name="edit-user-group-initials"]');
  $('.edit-team-display-name').first().text(name);

  name_input.val(name);
  team_edit_id = id;

  $('#edit-user-team-modal').toggleClass('modal-hidden');
}

const editUserTeam = (el) => {
  const form = $('#edit-user-team-form');
  const data = form.serializeArray();
  const name_input = form.find('input[name="edit_user_team_name"]');
  const name = name_input.val();
  const branch_select = form.find('select[name="branch_id"]');
  const branch_id = branch_select.val();

  if (!validData(data, form)) {
    return;
  }

  name_input.removeClass('input-error');

  if (name.length <= 4) {
    name_input.addClass('input-error');
    showNotification('error', 'The name must be at least 5 characters long.');
    return;
  }

  const data_to_send = {
    name,
    branch_id,
    id: team_edit_id
  };

  const initial_button_text = $(el).html();
  $(el).html('Saving...').prop('disabled', true).addClass('disabled');

  $.ajax({
    type: 'PUT',
    url: '/users/team/edit',
    data: data_to_send,
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'Team edited successfully.');
        setTimeout(() => {
          // window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

let delete_team_id = null;

const toggleOpenDeleteTeamModal = (el) => {
  $('#delete-team-confirm-modal').toggleClass('modal-hidden');
  const tr = $(el).parent().parent();
  delete_team_id = tr.data('team-id');
}

const deleteTeam = (el) => {
  const initial_button_text = $(el).html();

  $(el).html('Deleting...').prop('disabled', true).addClass('disabled');
  $.ajax({
    type: 'DELETE',
    url: '/users/team/delete',
    data: {
      id: delete_team_id,
    },
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'Team deleted successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

let user_id = null;

const openApproveUserModal = (el) => {
  $('#approve-user-modal').toggleClass('modal-hidden');
  const tr = $(el).parent().parent();
  user_id = tr.data('user-id');
}

const openDeclineUserModal = (el) => {
  $('#decline-user-modal').toggleClass('modal-hidden');
  const tr = $(el).parent().parent();
  user_id = tr.data('user-id');
}

const declineUserRegistration = (el) => {
  const initial_button_text = $(el).html();

  data = {
    id: user_id,
  }

  $(el).html('Declining...').prop('disabled', true).addClass('disabled');
  $.ajax({
    type: 'DELETE',
    url: '/users/decline',
    data: data,
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'User declined successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

const approveUserRegistration = (el) => {
  const initial_button_text = $(el).html();

  data = {
    id: user_id,
  }

  $(el).html('Approving...').prop('disabled', true).addClass('disabled');
  $.ajax({
    type: 'PUT',
    url: '/users/approve',
    data: data,
    success: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'User approved successfully.');
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}


const userRegistration1 = () => {
  const form = $('#new-user-registration-form');
  const data = form.serializeArray();
  const email = form.find('input[name="email"]');
  const phone = form.find('input[name="phone"]');
  const phoneVal = phone.val().trim();
  const emailVal = email.val().trim();
  const step1Filters = ['name', 'email', 'phone', 'id_no',
    'user_group_id', 'branch_id'];
  const filtered_data = data.filter((x) => step1Filters.includes(x.name));

  const isValidEmail = validEmail(emailVal);
  email.removeClass('input-error');
  if (emailVal.length !== 0) {
    if (!isValidEmail) {
      email.addClass('input-error');
      showNotification('error', 'Invalid email.');
      return;
    }
  }

  phone.removeClass('input-error');
  if (phoneVal.length !== 0 && phoneVal.length !== 10) {
    phone.addClass('input-error');
    showNotification('error', 'Invalid phone number. 10 digits required.');
  } else if (!isNumeric(phoneVal)) {
    phone.addClass('input-error');
    showNotification('error', 'Invalid phone number. Only digits allowed.');
  }

  if (validData(filtered_data, form)) {
    window.location.hash = '#step-2';
  }
}

const registerNewUser = (el) => {
  const form = $('#new-user-registration-form');
  const formData = new FormData(form[0]);

  const initial_button_text = $(el).html();
  $(el).html('Creating...').prop('disabled', true).addClass('disabled');
  toggleSavingIndicatorOverlay();

  $.ajax({
    type: 'POST',
    url: '/auth/register/user',
    data: formData,
    contentType: false,
    processData: false,
    success: (data) => {
      toggleSavingIndicatorOverlay();
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'User registered successfully.');
        setTimeout(() => {
          window.location.href = `users/${data['payload']['id']}`;
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      toggleSavingIndicatorOverlay();
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}

/**
 * @method ResendUserVerificationEmail
 * @description Resend user verification email
 * @param {object} el - The element that triggered the event
 * @param {string} id - The user id
 * @returns {void}
 */
const ResendUserVerificationEmail = (el, id) => {
  const initial_button_text = $(el).html();
  const overlay = $('#send-overlay');
  $(el).html('Sending...').prop('disabled', true).addClass('disabled');
  $(overlay).toggleClass('hide');
  $.ajax({
    type: 'POST',
    url: `/auth/register/resend_verification_email/${id}`,
    success: (data) => {
      overlay.toggleClass('hide');
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'Verification email sent successfully.');
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      overlay.toggleClass('hide');
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error']);
    }
  });
}


/**
 * @method ResetUserPassword
 * @description Reset user password
 * @param {object} el - The element that triggered the event
 * @param {string} id - The user id
 * @returns {void}
 */
const ResetUserPassword = (el, id) => {
  const initial_button_text = $(el).html();
  const overlay = $('#send-overlay');
  $(el).html('Resetting...').prop('disabled', true).addClass('disabled');
  $(overlay).toggleClass('hide');
  $.ajax({
    type: 'POST',
    url: `/auth/reset_password/${id}`,
    success: (data) => {
      overlay.toggleClass('hide');
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'Password email sent successfully.', 10);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      overlay.toggleClass('hide');
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error'], 10);
    }
  });
}


/**
 * @method ActivateDeactivateUser
 * @description Activate or deactivate user
 * @param {object} el - The element that triggered the event
 * @param {string} id - The user id
 * @returns {void}
 */
const ActivateDeactivateUser = (el, id) => {
  const initial_button_text = $(el).html();
  const overlay = $('#send-overlay');
  $(el).html('Resetting...').prop('disabled', true).addClass('disabled');
  $(overlay).toggleClass('hide');
  $.ajax({
    type: 'POST',
    url: `/auth/activate_or_deactivate_user/${id}`,
    success: (data) => {
      overlay.toggleClass('hide');
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', 'Processed successfully.', 10);
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      } else {
        showNotification('error', data['message']);
      }
    },
    error: (data) => {
      overlay.toggleClass('hide');
      $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', data['responseJSON']['error'], 10);
    }
  });
}


/**
 * @method updateUserInformation
 * @description Update user information
 * @param {object} el - The element that triggered the event
 * @param {string} user_id - The user id
 * @returns {void}
 */
const updateUserInformation = (el, user_id) => {
  const form = $('#update-user-personal-info');
  const data = form.serializeArray();
  const not_mandatory = ['nssf_no', 'nhif_no']

  if (validData(data, form, not_mandatory)) {
    const initial_button_text = $(el).html();
    $(el).html('Saving...').prop('disabled', true).addClass('disabled');

    $.ajax({
      type: 'PUT',
      url: `/users/${user_id}`,
      data: data,
      success: (data) => {
        $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
        if (data.success) {
          showNotification('success', 'User information updated successfully.');
          setTimeout(() => {
            window.location.reload();
          }, 1000);
        } else {
          showNotification('error', data['message']);
        }
      },
      error: (data) => {
        $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
        showNotification('error', data['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method updateAdministrativeInformation
 * @description Update administrative information
 * @param {object} el - The element that triggered the event
 * @param {string} user_id - The user id
 * @returns {void}
 */
const updateAdministrativeInformation = (el, user_id) => {
  const form = $('#update-user-admin-information');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_button_text = $(el).html();
    $(el).html('Saving...').prop('disabled', true).addClass('disabled');

    $.ajax({
      type: 'PUT',
      url: `/users/${user_id}/admin/edit`,
      data: data,
      success: (data) => {
        $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
        if (data.success) {
          showNotification('success', 'User information updated successfully.');
          setTimeout(() => {
            window.location.reload();
          }, 1000);
        } else {
          showNotification('error', data['message']);
        }
      },
      error: (data) => {
        $(el).html(initial_button_text).prop('disabled', false).removeClass('disabled');
        showNotification('error', data['responseJSON']['error']);
      }
    });
  }
}
