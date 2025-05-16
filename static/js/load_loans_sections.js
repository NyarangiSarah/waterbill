const toggleAdminSection = (sectionToShow) => {
  let parent = $('#admin-approval--level-containers');

  // Hide all sections except the one with id sectionToShow
  parent.children().each(function () {
    if ($(this).attr('id') !== sectionToShow) {
      $(this).addClass('hide');
    } else {
      $(this).removeClass('hide');
    }
  });
}
