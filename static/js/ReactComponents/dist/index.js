'use strict';

function _typeof(o) { "@babel/helpers - typeof"; return _typeof = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof(o); }
function _createForOfIteratorHelper(r, e) { var t = "undefined" != typeof Symbol && r[Symbol.iterator] || r["@@iterator"]; if (!t) { if (Array.isArray(r) || (t = _unsupportedIterableToArray(r)) || e && r && "number" == typeof r.length) { t && (r = t); var _n = 0, F = function F() {}; return { s: F, n: function n() { return _n >= r.length ? { done: !0 } : { done: !1, value: r[_n++] }; }, e: function e(r) { throw r; }, f: F }; } throw new TypeError("Invalid attempt to iterate non-iterable instance.\nIn order to be iterable, non-array objects must have a [Symbol.iterator]() method."); } var o, a = !0, u = !1; return { s: function s() { t = t.call(r); }, n: function n() { var r = t.next(); return a = r.done, r; }, e: function e(r) { u = !0, o = r; }, f: function f() { try { a || null == t["return"] || t["return"](); } finally { if (u) throw o; } } }; }
function _regeneratorRuntime() { "use strict"; /*! regenerator-runtime -- Copyright (c) 2014-present, Facebook, Inc. -- license (MIT): https://github.com/facebook/regenerator/blob/main/LICENSE */ _regeneratorRuntime = function _regeneratorRuntime() { return e; }; var t, e = {}, r = Object.prototype, n = r.hasOwnProperty, o = Object.defineProperty || function (t, e, r) { t[e] = r.value; }, i = "function" == typeof Symbol ? Symbol : {}, a = i.iterator || "@@iterator", c = i.asyncIterator || "@@asyncIterator", u = i.toStringTag || "@@toStringTag"; function define(t, e, r) { return Object.defineProperty(t, e, { value: r, enumerable: !0, configurable: !0, writable: !0 }), t[e]; } try { define({}, ""); } catch (t) { define = function define(t, e, r) { return t[e] = r; }; } function wrap(t, e, r, n) { var i = e && e.prototype instanceof Generator ? e : Generator, a = Object.create(i.prototype), c = new Context(n || []); return o(a, "_invoke", { value: makeInvokeMethod(t, r, c) }), a; } function tryCatch(t, e, r) { try { return { type: "normal", arg: t.call(e, r) }; } catch (t) { return { type: "throw", arg: t }; } } e.wrap = wrap; var h = "suspendedStart", l = "suspendedYield", f = "executing", s = "completed", y = {}; function Generator() {} function GeneratorFunction() {} function GeneratorFunctionPrototype() {} var p = {}; define(p, a, function () { return this; }); var d = Object.getPrototypeOf, v = d && d(d(values([]))); v && v !== r && n.call(v, a) && (p = v); var g = GeneratorFunctionPrototype.prototype = Generator.prototype = Object.create(p); function defineIteratorMethods(t) { ["next", "throw", "return"].forEach(function (e) { define(t, e, function (t) { return this._invoke(e, t); }); }); } function AsyncIterator(t, e) { function invoke(r, o, i, a) { var c = tryCatch(t[r], t, o); if ("throw" !== c.type) { var u = c.arg, h = u.value; return h && "object" == _typeof(h) && n.call(h, "__await") ? e.resolve(h.__await).then(function (t) { invoke("next", t, i, a); }, function (t) { invoke("throw", t, i, a); }) : e.resolve(h).then(function (t) { u.value = t, i(u); }, function (t) { return invoke("throw", t, i, a); }); } a(c.arg); } var r; o(this, "_invoke", { value: function value(t, n) { function callInvokeWithMethodAndArg() { return new e(function (e, r) { invoke(t, n, e, r); }); } return r = r ? r.then(callInvokeWithMethodAndArg, callInvokeWithMethodAndArg) : callInvokeWithMethodAndArg(); } }); } function makeInvokeMethod(e, r, n) { var o = h; return function (i, a) { if (o === f) throw Error("Generator is already running"); if (o === s) { if ("throw" === i) throw a; return { value: t, done: !0 }; } for (n.method = i, n.arg = a;;) { var c = n.delegate; if (c) { var u = maybeInvokeDelegate(c, n); if (u) { if (u === y) continue; return u; } } if ("next" === n.method) n.sent = n._sent = n.arg;else if ("throw" === n.method) { if (o === h) throw o = s, n.arg; n.dispatchException(n.arg); } else "return" === n.method && n.abrupt("return", n.arg); o = f; var p = tryCatch(e, r, n); if ("normal" === p.type) { if (o = n.done ? s : l, p.arg === y) continue; return { value: p.arg, done: n.done }; } "throw" === p.type && (o = s, n.method = "throw", n.arg = p.arg); } }; } function maybeInvokeDelegate(e, r) { var n = r.method, o = e.iterator[n]; if (o === t) return r.delegate = null, "throw" === n && e.iterator["return"] && (r.method = "return", r.arg = t, maybeInvokeDelegate(e, r), "throw" === r.method) || "return" !== n && (r.method = "throw", r.arg = new TypeError("The iterator does not provide a '" + n + "' method")), y; var i = tryCatch(o, e.iterator, r.arg); if ("throw" === i.type) return r.method = "throw", r.arg = i.arg, r.delegate = null, y; var a = i.arg; return a ? a.done ? (r[e.resultName] = a.value, r.next = e.nextLoc, "return" !== r.method && (r.method = "next", r.arg = t), r.delegate = null, y) : a : (r.method = "throw", r.arg = new TypeError("iterator result is not an object"), r.delegate = null, y); } function pushTryEntry(t) { var e = { tryLoc: t[0] }; 1 in t && (e.catchLoc = t[1]), 2 in t && (e.finallyLoc = t[2], e.afterLoc = t[3]), this.tryEntries.push(e); } function resetTryEntry(t) { var e = t.completion || {}; e.type = "normal", delete e.arg, t.completion = e; } function Context(t) { this.tryEntries = [{ tryLoc: "root" }], t.forEach(pushTryEntry, this), this.reset(!0); } function values(e) { if (e || "" === e) { var r = e[a]; if (r) return r.call(e); if ("function" == typeof e.next) return e; if (!isNaN(e.length)) { var o = -1, i = function next() { for (; ++o < e.length;) if (n.call(e, o)) return next.value = e[o], next.done = !1, next; return next.value = t, next.done = !0, next; }; return i.next = i; } } throw new TypeError(_typeof(e) + " is not iterable"); } return GeneratorFunction.prototype = GeneratorFunctionPrototype, o(g, "constructor", { value: GeneratorFunctionPrototype, configurable: !0 }), o(GeneratorFunctionPrototype, "constructor", { value: GeneratorFunction, configurable: !0 }), GeneratorFunction.displayName = define(GeneratorFunctionPrototype, u, "GeneratorFunction"), e.isGeneratorFunction = function (t) { var e = "function" == typeof t && t.constructor; return !!e && (e === GeneratorFunction || "GeneratorFunction" === (e.displayName || e.name)); }, e.mark = function (t) { return Object.setPrototypeOf ? Object.setPrototypeOf(t, GeneratorFunctionPrototype) : (t.__proto__ = GeneratorFunctionPrototype, define(t, u, "GeneratorFunction")), t.prototype = Object.create(g), t; }, e.awrap = function (t) { return { __await: t }; }, defineIteratorMethods(AsyncIterator.prototype), define(AsyncIterator.prototype, c, function () { return this; }), e.AsyncIterator = AsyncIterator, e.async = function (t, r, n, o, i) { void 0 === i && (i = Promise); var a = new AsyncIterator(wrap(t, r, n, o), i); return e.isGeneratorFunction(r) ? a : a.next().then(function (t) { return t.done ? t.value : a.next(); }); }, defineIteratorMethods(g), define(g, u, "Generator"), define(g, a, function () { return this; }), define(g, "toString", function () { return "[object Generator]"; }), e.keys = function (t) { var e = Object(t), r = []; for (var n in e) r.push(n); return r.reverse(), function next() { for (; r.length;) { var t = r.pop(); if (t in e) return next.value = t, next.done = !1, next; } return next.done = !0, next; }; }, e.values = values, Context.prototype = { constructor: Context, reset: function reset(e) { if (this.prev = 0, this.next = 0, this.sent = this._sent = t, this.done = !1, this.delegate = null, this.method = "next", this.arg = t, this.tryEntries.forEach(resetTryEntry), !e) for (var r in this) "t" === r.charAt(0) && n.call(this, r) && !isNaN(+r.slice(1)) && (this[r] = t); }, stop: function stop() { this.done = !0; var t = this.tryEntries[0].completion; if ("throw" === t.type) throw t.arg; return this.rval; }, dispatchException: function dispatchException(e) { if (this.done) throw e; var r = this; function handle(n, o) { return a.type = "throw", a.arg = e, r.next = n, o && (r.method = "next", r.arg = t), !!o; } for (var o = this.tryEntries.length - 1; o >= 0; --o) { var i = this.tryEntries[o], a = i.completion; if ("root" === i.tryLoc) return handle("end"); if (i.tryLoc <= this.prev) { var c = n.call(i, "catchLoc"), u = n.call(i, "finallyLoc"); if (c && u) { if (this.prev < i.catchLoc) return handle(i.catchLoc, !0); if (this.prev < i.finallyLoc) return handle(i.finallyLoc); } else if (c) { if (this.prev < i.catchLoc) return handle(i.catchLoc, !0); } else { if (!u) throw Error("try statement without catch or finally"); if (this.prev < i.finallyLoc) return handle(i.finallyLoc); } } } }, abrupt: function abrupt(t, e) { for (var r = this.tryEntries.length - 1; r >= 0; --r) { var o = this.tryEntries[r]; if (o.tryLoc <= this.prev && n.call(o, "finallyLoc") && this.prev < o.finallyLoc) { var i = o; break; } } i && ("break" === t || "continue" === t) && i.tryLoc <= e && e <= i.finallyLoc && (i = null); var a = i ? i.completion : {}; return a.type = t, a.arg = e, i ? (this.method = "next", this.next = i.finallyLoc, y) : this.complete(a); }, complete: function complete(t, e) { if ("throw" === t.type) throw t.arg; return "break" === t.type || "continue" === t.type ? this.next = t.arg : "return" === t.type ? (this.rval = this.arg = t.arg, this.method = "return", this.next = "end") : "normal" === t.type && e && (this.next = e), y; }, finish: function finish(t) { for (var e = this.tryEntries.length - 1; e >= 0; --e) { var r = this.tryEntries[e]; if (r.finallyLoc === t) return this.complete(r.completion, r.afterLoc), resetTryEntry(r), y; } }, "catch": function _catch(t) { for (var e = this.tryEntries.length - 1; e >= 0; --e) { var r = this.tryEntries[e]; if (r.tryLoc === t) { var n = r.completion; if ("throw" === n.type) { var o = n.arg; resetTryEntry(r); } return o; } } throw Error("illegal catch attempt"); }, delegateYield: function delegateYield(e, r, n) { return this.delegate = { iterator: values(e), resultName: r, nextLoc: n }, "next" === this.method && (this.arg = t), y; } }, e; }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), !0).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(e, r, t) { return (r = _toPropertyKey(r)) in e ? Object.defineProperty(e, r, { value: t, enumerable: !0, configurable: !0, writable: !0 }) : e[r] = t, e; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == _typeof(i) ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != _typeof(t) || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r || "default"); if ("object" != _typeof(i)) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function asyncGeneratorStep(n, t, e, r, o, a, c) { try { var i = n[a](c), u = i.value; } catch (n) { return void e(n); } i.done ? t(u) : Promise.resolve(u).then(r, o); }
function _asyncToGenerator(n) { return function () { var t = this, e = arguments; return new Promise(function (r, o) { var a = n.apply(t, e); function _next(n) { asyncGeneratorStep(a, r, o, _next, _throw, "next", n); } function _throw(n) { asyncGeneratorStep(a, r, o, _next, _throw, "throw", n); } _next(void 0); }); }; }
function _slicedToArray(r, e) { return _arrayWithHoles(r) || _iterableToArrayLimit(r, e) || _unsupportedIterableToArray(r, e) || _nonIterableRest(); }
function _nonIterableRest() { throw new TypeError("Invalid attempt to destructure non-iterable instance.\nIn order to be iterable, non-array objects must have a [Symbol.iterator]() method."); }
function _unsupportedIterableToArray(r, a) { if (r) { if ("string" == typeof r) return _arrayLikeToArray(r, a); var t = {}.toString.call(r).slice(8, -1); return "Object" === t && r.constructor && (t = r.constructor.name), "Map" === t || "Set" === t ? Array.from(r) : "Arguments" === t || /^(?:Ui|I)nt(?:8|16|32)(?:Clamped)?Array$/.test(t) ? _arrayLikeToArray(r, a) : void 0; } }
function _arrayLikeToArray(r, a) { (null == a || a > r.length) && (a = r.length); for (var e = 0, n = Array(a); e < a; e++) n[e] = r[e]; return n; }
function _iterableToArrayLimit(r, l) { var t = null == r ? null : "undefined" != typeof Symbol && r[Symbol.iterator] || r["@@iterator"]; if (null != t) { var e, n, i, u, a = [], f = !0, o = !1; try { if (i = (t = t.call(r)).next, 0 === l) { if (Object(t) !== t) return; f = !1; } else for (; !(f = (e = i.call(t)).done) && (a.push(e.value), a.length !== l); f = !0); } catch (r) { o = !0, n = r; } finally { try { if (!f && null != t["return"] && (u = t["return"](), Object(u) !== u)) return; } finally { if (o) throw n; } } return a; } }
function _arrayWithHoles(r) { if (Array.isArray(r)) return r; }
var useState = React.useState;
var useEffect = React.useEffect;

/**
 * @method DisbursementCollectionTemplateComponent
 * @description DisbursementCollectionTemplateComponent component for the disbursements and collections pages
 * @returns {ReactComponent}
 */
var DisbursementCollectionTemplateComponent = function DisbursementCollectionTemplateComponent(_ref) {
  var baseSection = _ref.baseSection,
    sectionUrl = _ref.sectionUrl;
  var _useState = useState([]),
    _useState2 = _slicedToArray(_useState, 2),
    data = _useState2[0],
    setData = _useState2[1];
  var _useState3 = useState(false),
    _useState4 = _slicedToArray(_useState3, 2),
    dataLoaded = _useState4[0],
    setDataLoaded = _useState4[1];
  var _useState5 = useState({}),
    _useState6 = _slicedToArray(_useState5, 2),
    cache = _useState6[0],
    setCache = _useState6[1];
  var _useState7 = useState({}),
    _useState8 = _slicedToArray(_useState7, 2),
    dateStrings = _useState8[0],
    setDateStrings = _useState8[1];
  var _useState9 = useState('today'),
    _useState10 = _slicedToArray(_useState9, 2),
    section = _useState10[0],
    setSection = _useState10[1];
  var urls = {
    'disbursements': "/loans?title=Disbursements-".concat(section, "&status=3|4|5&status_retrieval=status&disbursed_at=").concat(dateStrings[section], "&disbursed_at_retrieval=disbursed_at"),
    'collections': "/allocations?title=Collections-".concat(section, "&payment_status=true&payment_status_retrieval=is_allocated&payment_date=").concat(dateStrings[section], "&payment_date_retrieval=payment_date&allocation_type=0|2|3|4|5|6|7&allocation_type_retrieval=allocation_type")
  };

  /**
   * @method fetchData
   * @description fetch data from url or from cache
   * @param {String} urlToFetch url to fetch data
   * @returns {void}
   */
  var fetchData = /*#__PURE__*/function () {
    var _ref2 = _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee(urlToFetch) {
      var response, json;
      return _regeneratorRuntime().wrap(function _callee$(_context) {
        while (1) switch (_context.prev = _context.next) {
          case 0:
            if (!(urlToFetch in cache)) {
              _context.next = 2;
              break;
            }
            return _context.abrupt("return", {
              success: true,
              data: cache[urlToFetch]
            });
          case 2:
            _context.prev = 2;
            _context.next = 5;
            return fetch(urlToFetch);
          case 5:
            response = _context.sent;
            _context.next = 8;
            return response.json();
          case 8:
            json = _context.sent;
            setCache(_objectSpread(_objectSpread({}, cache), {}, _defineProperty({}, urlToFetch, json)));
            return _context.abrupt("return", {
              success: true,
              data: json
            });
          case 13:
            _context.prev = 13;
            _context.t0 = _context["catch"](2);
            showNotification('error', "Error fetching ".concat(baseSection, " data"));
            return _context.abrupt("return", {
              success: false
            });
          case 17:
          case "end":
            return _context.stop();
        }
      }, _callee, null, [[2, 13]]);
    }));
    return function fetchData(_x) {
      return _ref2.apply(this, arguments);
    };
  }();

  /**
   * @method handleDataFetching
   * @description fetches data from url
   * @param {String} urlToFetch url to fetch the data
   * @returns {void}
   */
  var handleDataFetching = /*#__PURE__*/function () {
    var _ref3 = _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee2() {
      var urlToFetch,
        res,
        _args2 = arguments;
      return _regeneratorRuntime().wrap(function _callee2$(_context2) {
        while (1) switch (_context2.prev = _context2.next) {
          case 0:
            urlToFetch = _args2.length > 0 && _args2[0] !== undefined ? _args2[0] : sectionUrl;
            setDataLoaded(false);
            _context2.next = 4;
            return fetchData(urlToFetch);
          case 4:
            res = _context2.sent;
            if (res.success) {
              setData(res.data['payload']);
              setDataLoaded(true);
            }
          case 6:
          case "end":
            return _context2.stop();
        }
      }, _callee2);
    }));
    return function handleDataFetching() {
      return _ref3.apply(this, arguments);
    };
  }();
  useEffect(function () {
    var root = $('#disbursements') || $('#collections');
    var today = root.data('today');
    var wtd = root.data('wtd');
    var mtd = root.data('mtd');
    setDateStrings(_objectSpread(_objectSpread({}, dateStrings), {}, {
      today: today,
      wtd: wtd,
      mtd: mtd
    }));
    _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee3() {
      return _regeneratorRuntime().wrap(function _callee3$(_context3) {
        while (1) switch (_context3.prev = _context3.next) {
          case 0:
            handleDataFetching();
          case 1:
          case "end":
            return _context3.stop();
        }
      }, _callee3);
    }))();
  }, []);

  /**
   * @method totalAmnt
   * @param {Array} array - The array containing the data to generate total amounts
   * @returns {void}
   */
  var totalAmnt = function totalAmnt(array) {
    var amount = array.reduce(function (acc, curr) {
      return acc + curr.amount;
    }, 0);
    return amount;
  };

  /**
   * @method changeActive
   * @description changes the active content section with it's data
   * @param {Element} e - The element being clicked
   * @param {String} url - The url to fetch the data
   * @param {String} newSection - The section for data, i.e today, wtd, mtd
   * @returns {void}
   */
  var changeActive = function changeActive(e, url) {
    var newSection = arguments.length > 2 && arguments[2] !== undefined ? arguments[2] : 'today';
    var target = e.currentTarget;
    var parent = target.parentElement;
    var children = parent.children;
    var _iterator = _createForOfIteratorHelper(children),
      _step;
    try {
      for (_iterator.s(); !(_step = _iterator.n()).done;) {
        var child = _step.value;
        if (child === target) {
          child.classList.add('active');
        } else {
          child.classList.remove('active');
        }
      }
    } catch (err) {
      _iterator.e(err);
    } finally {
      _iterator.f();
    }
    handleDataFetching(url || sectionUrl);
    setSection(newSection);
  };
  var data_length = Object.keys(data).length;
  var per_div = data_length > 4 ? data_length / 2 : data_length;
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
    className: "date-nav flex-row-left vert-hor-center"
  }, /*#__PURE__*/React.createElement("div", {
    className: "icon"
  }, /*#__PURE__*/React.createElement("i", {
    className: "fi fi-rs-calendar"
  })), /*#__PURE__*/React.createElement("div", {
    className: "active",
    onClick: function onClick(e) {
      return changeActive(e, sectionUrl, 'today');
    }
  }, /*#__PURE__*/React.createElement("p", null, "Today")), /*#__PURE__*/React.createElement("div", {
    onClick: function onClick(e) {
      return changeActive(e, "/api/".concat(baseSection, "/wtd"), 'wtd');
    }
  }, /*#__PURE__*/React.createElement("p", null, "Week to date")), /*#__PURE__*/React.createElement("div", {
    onClick: function onClick(e) {
      return changeActive(e, "/api/".concat(baseSection, "/mtd"), 'mtd');
    }
  }, /*#__PURE__*/React.createElement("p", null, "Month to date"))), dataLoaded ? /*#__PURE__*/React.createElement(React.Fragment, null, data_length > 0 ? /*#__PURE__*/React.createElement("div", {
    className: "content flex-row-left",
    style: {
      minHeight: '150px'
    }
  }, /*#__PURE__*/React.createElement("div", {
    className: "div-l"
  }, Object.entries(data).slice(0, per_div).map(function (item, index) {
    return /*#__PURE__*/React.createElement("a", {
      href: "".concat(urls[baseSection], "&branch=").concat(item[1][0]['branch']['id'], "&branch_retrieval=branch.id")
    }, /*#__PURE__*/React.createElement("div", {
      className: "entry flex-row-left vert-hor-center",
      key: index
    }, /*#__PURE__*/React.createElement("div", {
      className: "icon"
    }, /*#__PURE__*/React.createElement("i", {
      className: "fi fi-rs-building"
    })), /*#__PURE__*/React.createElement("p", {
      className: "branch"
    }, item[0]), /*#__PURE__*/React.createElement("p", {
      className: "amount"
    }, numberWithCommas(totalAmnt(item[1])))));
  })), /*#__PURE__*/React.createElement("div", {
    className: "div-r"
  }, Object.entries(data).slice(per_div).map(function (item, index) {
    return /*#__PURE__*/React.createElement("a", {
      href: "".concat(urls[baseSection], "&branch=").concat(item[1][0]['branch']['id'], "&branch_retrieval=branch.id")
    }, /*#__PURE__*/React.createElement("div", {
      className: "entry flex-row-left vert-hor-center",
      key: index
    }, /*#__PURE__*/React.createElement("div", {
      className: "icon"
    }, /*#__PURE__*/React.createElement("i", {
      className: "fi fi-rs-building"
    })), /*#__PURE__*/React.createElement("p", {
      className: "branch"
    }, item[0]), /*#__PURE__*/React.createElement("p", {
      className: "amount"
    }, numberWithCommas(totalAmnt(item[1])))));
  }))) : /*#__PURE__*/React.createElement("div", {
    className: "flex-col-center vert-hor-center",
    style: {
      minHeight: '200px'
    }
  }, /*#__PURE__*/React.createElement("p", null, "No ", baseSection, " data found."))) : /*#__PURE__*/React.createElement(DataSpinner, {
    height: '250px'
  }));
};

/**
 * @method Disbursements
 * @description Disbursements component for the disbursements page
 * @return {ReactComponent}
 */
var Disbursements = function Disbursements() {
  // return (<DisbursementCollectionTemplateComponent baseSection="disbursements" sectionUrl="/api/disbursements/today" />);
};

/**
 * @method Collections
 * @description Collections component for the collections page
 * @returns {ReactComponent}
 */
var Collections = function Collections() {
  // return (<DisbursementCollectionTemplateComponent baseSection="collections" sectionUrl="/api/collections/today" />);
};

/**
 * ========================================================
 * Rendering of the components to the respective root elements
 * ========================================================
 */

// Disbursements root
var disbursementsRoot = ReactDOM.createRoot(document.getElementById('disbursements'));
disbursementsRoot.render(/*#__PURE__*/React.createElement(Disbursements, null));

// Collections root
var collectionsRoot = ReactDOM.createRoot(document.getElementById('collections'));
collectionsRoot.render(/*#__PURE__*/React.createElement(Collections, null));