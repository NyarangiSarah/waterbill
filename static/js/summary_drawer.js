const spinner = $('#spinner');
spinner.addClass('hide');

const toggleSummaryDrawerVisibility = (id = null) => {
  if (id !== null) {
    $(`#${id}`).toggleClass('hidden');
    return;
  }
  $('#summary-drawer').toggleClass('hidden');
}

const openSummaryDrawer = (mainDivSecId, subSecClass, secTitle, url, callBack, dataPicker = null) => {
  const mainDivSec = $(`#summary-drawer-${mainDivSecId}`);
  const parentDiv = mainDivSec.parent();
  const subSecFullClassName = `summary-drawer-${mainDivSecId}-${subSecClass}`;
  const subSection = mainDivSec.find(`.${subSecFullClassName}`)[0];
  const children = mainDivSec.children();
  const childrenOfParentDiv = parentDiv.children();
  const title_paragraph = $('#summary-drawer-header-title p');

  $(title_paragraph).text(secTitle);

  childrenOfParentDiv.each((index, child) => {
    if ($(child).attr('id') === mainDivSec.attr('id')) {
      $(mainDivSec).removeClass('hide');
    } else {
      $(child).addClass('hide');
    }
  });


  // show child
  children.each(function (index, child) {
    if (child === subSection) {
      $(subSection).removeClass('hide');
    } else {
      $(child).addClass('hide');
    }
  });

  toggleSummaryDrawerVisibility();
}
