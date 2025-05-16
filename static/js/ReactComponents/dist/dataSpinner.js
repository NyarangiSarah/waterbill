"use strict";

var DataSpinner = function DataSpinner(_ref) {
  var height = _ref.height;
  return /*#__PURE__*/React.createElement("div", {
    className: "flex-col-center vert-hor-center",
    style: {
      minHeight: '220px',
      height: height || '100%'
    }
  }, /*#__PURE__*/React.createElement("div", {
    className: "lds-ring"
  }, /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null)));
};