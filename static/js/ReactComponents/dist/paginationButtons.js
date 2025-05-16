"use strict";

/**
 * @method PaginationButtons
 * @param {object} props - page (The current page we are in), totalPages (All pages),
 * setPage(Method to change the page state)
 * @description Returns the pagination buttons
 * @returns {JSX}
 */
var PaginationButtons = function PaginationButtons(_ref) {
  var page = _ref.page,
    setPage = _ref.setPage,
    totalPages = _ref.totalPages;
  var prevPage = function prevPage() {
    if (page > 1) {
      setPage(page - 1);
    }
  };
  var nextPage = function nextPage() {
    if (page < totalPages) {
      setPage(page + 1);
    }
  };
  return /*#__PURE__*/React.createElement("div", {
    className: "pagination-buttons flex-row-right vert-hor-center"
  }, /*#__PURE__*/React.createElement("div", {
    className: "pagination-button ".concat(page === 1 ? 'disabled' : ''),
    onClick: prevPage
  }, /*#__PURE__*/React.createElement("p", null, /*#__PURE__*/React.createElement("i", {
    className: "fi fi-rs-arrow-left"
  }))), /*#__PURE__*/React.createElement("div", {
    className: "page-counter fs-0-8"
  }, "Page", /*#__PURE__*/React.createElement("span", {
    className: "secondary-color bold"
  }, " ", page), " of", /*#__PURE__*/React.createElement("span", {
    className: "bold"
  }, " ", totalPages)), /*#__PURE__*/React.createElement("div", {
    className: "pagination-button ".concat(page === totalPages ? 'disabled' : ''),
    onClick: nextPage
  }, /*#__PURE__*/React.createElement("p", null, /*#__PURE__*/React.createElement("i", {
    className: "fi fi-rs-arrow-right"
  }))));
};