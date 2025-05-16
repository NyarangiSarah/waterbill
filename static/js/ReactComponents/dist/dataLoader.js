"use strict";

function _typeof(o) { "@babel/helpers - typeof"; return _typeof = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof(o); }
function _toConsumableArray(r) { return _arrayWithoutHoles(r) || _iterableToArray(r) || _unsupportedIterableToArray(r) || _nonIterableSpread(); }
function _nonIterableSpread() { throw new TypeError("Invalid attempt to spread non-iterable instance.\nIn order to be iterable, non-array objects must have a [Symbol.iterator]() method."); }
function _iterableToArray(r) { if ("undefined" != typeof Symbol && null != r[Symbol.iterator] || null != r["@@iterator"]) return Array.from(r); }
function _arrayWithoutHoles(r) { if (Array.isArray(r)) return _arrayLikeToArray(r); }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), !0).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(e, r, t) { return (r = _toPropertyKey(r)) in e ? Object.defineProperty(e, r, { value: t, enumerable: !0, configurable: !0, writable: !0 }) : e[r] = t, e; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == _typeof(i) ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != _typeof(t) || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r || "default"); if ("object" != _typeof(i)) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function _regeneratorRuntime() { "use strict"; /*! regenerator-runtime -- Copyright (c) 2014-present, Facebook, Inc. -- license (MIT): https://github.com/facebook/regenerator/blob/main/LICENSE */ _regeneratorRuntime = function _regeneratorRuntime() { return e; }; var t, e = {}, r = Object.prototype, n = r.hasOwnProperty, o = Object.defineProperty || function (t, e, r) { t[e] = r.value; }, i = "function" == typeof Symbol ? Symbol : {}, a = i.iterator || "@@iterator", c = i.asyncIterator || "@@asyncIterator", u = i.toStringTag || "@@toStringTag"; function define(t, e, r) { return Object.defineProperty(t, e, { value: r, enumerable: !0, configurable: !0, writable: !0 }), t[e]; } try { define({}, ""); } catch (t) { define = function define(t, e, r) { return t[e] = r; }; } function wrap(t, e, r, n) { var i = e && e.prototype instanceof Generator ? e : Generator, a = Object.create(i.prototype), c = new Context(n || []); return o(a, "_invoke", { value: makeInvokeMethod(t, r, c) }), a; } function tryCatch(t, e, r) { try { return { type: "normal", arg: t.call(e, r) }; } catch (t) { return { type: "throw", arg: t }; } } e.wrap = wrap; var h = "suspendedStart", l = "suspendedYield", f = "executing", s = "completed", y = {}; function Generator() {} function GeneratorFunction() {} function GeneratorFunctionPrototype() {} var p = {}; define(p, a, function () { return this; }); var d = Object.getPrototypeOf, v = d && d(d(values([]))); v && v !== r && n.call(v, a) && (p = v); var g = GeneratorFunctionPrototype.prototype = Generator.prototype = Object.create(p); function defineIteratorMethods(t) { ["next", "throw", "return"].forEach(function (e) { define(t, e, function (t) { return this._invoke(e, t); }); }); } function AsyncIterator(t, e) { function invoke(r, o, i, a) { var c = tryCatch(t[r], t, o); if ("throw" !== c.type) { var u = c.arg, h = u.value; return h && "object" == _typeof(h) && n.call(h, "__await") ? e.resolve(h.__await).then(function (t) { invoke("next", t, i, a); }, function (t) { invoke("throw", t, i, a); }) : e.resolve(h).then(function (t) { u.value = t, i(u); }, function (t) { return invoke("throw", t, i, a); }); } a(c.arg); } var r; o(this, "_invoke", { value: function value(t, n) { function callInvokeWithMethodAndArg() { return new e(function (e, r) { invoke(t, n, e, r); }); } return r = r ? r.then(callInvokeWithMethodAndArg, callInvokeWithMethodAndArg) : callInvokeWithMethodAndArg(); } }); } function makeInvokeMethod(e, r, n) { var o = h; return function (i, a) { if (o === f) throw Error("Generator is already running"); if (o === s) { if ("throw" === i) throw a; return { value: t, done: !0 }; } for (n.method = i, n.arg = a;;) { var c = n.delegate; if (c) { var u = maybeInvokeDelegate(c, n); if (u) { if (u === y) continue; return u; } } if ("next" === n.method) n.sent = n._sent = n.arg;else if ("throw" === n.method) { if (o === h) throw o = s, n.arg; n.dispatchException(n.arg); } else "return" === n.method && n.abrupt("return", n.arg); o = f; var p = tryCatch(e, r, n); if ("normal" === p.type) { if (o = n.done ? s : l, p.arg === y) continue; return { value: p.arg, done: n.done }; } "throw" === p.type && (o = s, n.method = "throw", n.arg = p.arg); } }; } function maybeInvokeDelegate(e, r) { var n = r.method, o = e.iterator[n]; if (o === t) return r.delegate = null, "throw" === n && e.iterator["return"] && (r.method = "return", r.arg = t, maybeInvokeDelegate(e, r), "throw" === r.method) || "return" !== n && (r.method = "throw", r.arg = new TypeError("The iterator does not provide a '" + n + "' method")), y; var i = tryCatch(o, e.iterator, r.arg); if ("throw" === i.type) return r.method = "throw", r.arg = i.arg, r.delegate = null, y; var a = i.arg; return a ? a.done ? (r[e.resultName] = a.value, r.next = e.nextLoc, "return" !== r.method && (r.method = "next", r.arg = t), r.delegate = null, y) : a : (r.method = "throw", r.arg = new TypeError("iterator result is not an object"), r.delegate = null, y); } function pushTryEntry(t) { var e = { tryLoc: t[0] }; 1 in t && (e.catchLoc = t[1]), 2 in t && (e.finallyLoc = t[2], e.afterLoc = t[3]), this.tryEntries.push(e); } function resetTryEntry(t) { var e = t.completion || {}; e.type = "normal", delete e.arg, t.completion = e; } function Context(t) { this.tryEntries = [{ tryLoc: "root" }], t.forEach(pushTryEntry, this), this.reset(!0); } function values(e) { if (e || "" === e) { var r = e[a]; if (r) return r.call(e); if ("function" == typeof e.next) return e; if (!isNaN(e.length)) { var o = -1, i = function next() { for (; ++o < e.length;) if (n.call(e, o)) return next.value = e[o], next.done = !1, next; return next.value = t, next.done = !0, next; }; return i.next = i; } } throw new TypeError(_typeof(e) + " is not iterable"); } return GeneratorFunction.prototype = GeneratorFunctionPrototype, o(g, "constructor", { value: GeneratorFunctionPrototype, configurable: !0 }), o(GeneratorFunctionPrototype, "constructor", { value: GeneratorFunction, configurable: !0 }), GeneratorFunction.displayName = define(GeneratorFunctionPrototype, u, "GeneratorFunction"), e.isGeneratorFunction = function (t) { var e = "function" == typeof t && t.constructor; return !!e && (e === GeneratorFunction || "GeneratorFunction" === (e.displayName || e.name)); }, e.mark = function (t) { return Object.setPrototypeOf ? Object.setPrototypeOf(t, GeneratorFunctionPrototype) : (t.__proto__ = GeneratorFunctionPrototype, define(t, u, "GeneratorFunction")), t.prototype = Object.create(g), t; }, e.awrap = function (t) { return { __await: t }; }, defineIteratorMethods(AsyncIterator.prototype), define(AsyncIterator.prototype, c, function () { return this; }), e.AsyncIterator = AsyncIterator, e.async = function (t, r, n, o, i) { void 0 === i && (i = Promise); var a = new AsyncIterator(wrap(t, r, n, o), i); return e.isGeneratorFunction(r) ? a : a.next().then(function (t) { return t.done ? t.value : a.next(); }); }, defineIteratorMethods(g), define(g, u, "Generator"), define(g, a, function () { return this; }), define(g, "toString", function () { return "[object Generator]"; }), e.keys = function (t) { var e = Object(t), r = []; for (var n in e) r.push(n); return r.reverse(), function next() { for (; r.length;) { var t = r.pop(); if (t in e) return next.value = t, next.done = !1, next; } return next.done = !0, next; }; }, e.values = values, Context.prototype = { constructor: Context, reset: function reset(e) { if (this.prev = 0, this.next = 0, this.sent = this._sent = t, this.done = !1, this.delegate = null, this.method = "next", this.arg = t, this.tryEntries.forEach(resetTryEntry), !e) for (var r in this) "t" === r.charAt(0) && n.call(this, r) && !isNaN(+r.slice(1)) && (this[r] = t); }, stop: function stop() { this.done = !0; var t = this.tryEntries[0].completion; if ("throw" === t.type) throw t.arg; return this.rval; }, dispatchException: function dispatchException(e) { if (this.done) throw e; var r = this; function handle(n, o) { return a.type = "throw", a.arg = e, r.next = n, o && (r.method = "next", r.arg = t), !!o; } for (var o = this.tryEntries.length - 1; o >= 0; --o) { var i = this.tryEntries[o], a = i.completion; if ("root" === i.tryLoc) return handle("end"); if (i.tryLoc <= this.prev) { var c = n.call(i, "catchLoc"), u = n.call(i, "finallyLoc"); if (c && u) { if (this.prev < i.catchLoc) return handle(i.catchLoc, !0); if (this.prev < i.finallyLoc) return handle(i.finallyLoc); } else if (c) { if (this.prev < i.catchLoc) return handle(i.catchLoc, !0); } else { if (!u) throw Error("try statement without catch or finally"); if (this.prev < i.finallyLoc) return handle(i.finallyLoc); } } } }, abrupt: function abrupt(t, e) { for (var r = this.tryEntries.length - 1; r >= 0; --r) { var o = this.tryEntries[r]; if (o.tryLoc <= this.prev && n.call(o, "finallyLoc") && this.prev < o.finallyLoc) { var i = o; break; } } i && ("break" === t || "continue" === t) && i.tryLoc <= e && e <= i.finallyLoc && (i = null); var a = i ? i.completion : {}; return a.type = t, a.arg = e, i ? (this.method = "next", this.next = i.finallyLoc, y) : this.complete(a); }, complete: function complete(t, e) { if ("throw" === t.type) throw t.arg; return "break" === t.type || "continue" === t.type ? this.next = t.arg : "return" === t.type ? (this.rval = this.arg = t.arg, this.method = "return", this.next = "end") : "normal" === t.type && e && (this.next = e), y; }, finish: function finish(t) { for (var e = this.tryEntries.length - 1; e >= 0; --e) { var r = this.tryEntries[e]; if (r.finallyLoc === t) return this.complete(r.completion, r.afterLoc), resetTryEntry(r), y; } }, "catch": function _catch(t) { for (var e = this.tryEntries.length - 1; e >= 0; --e) { var r = this.tryEntries[e]; if (r.tryLoc === t) { var n = r.completion; if ("throw" === n.type) { var o = n.arg; resetTryEntry(r); } return o; } } throw Error("illegal catch attempt"); }, delegateYield: function delegateYield(e, r, n) { return this.delegate = { iterator: values(e), resultName: r, nextLoc: n }, "next" === this.method && (this.arg = t), y; } }, e; }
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
var DataLoader = function DataLoader(_ref) {
  var Content = _ref.Content,
    url = _ref.url,
    _ref$sectionPageName = _ref.sectionPageName,
    sectionPageName = _ref$sectionPageName === void 0 ? null : _ref$sectionPageName;
  var defaultUrl = url;
  var _useState = useState([]),
    _useState2 = _slicedToArray(_useState, 2),
    data = _useState2[0],
    setData = _useState2[1];
  var _useState3 = useState({}),
    _useState4 = _slicedToArray(_useState3, 2),
    additionalData = _useState4[0],
    setAdditionalData = _useState4[1];
  var _useState5 = useState(false),
    _useState6 = _slicedToArray(_useState5, 2),
    dataLoaded = _useState6[0],
    setDataLoaded = _useState6[1];
  var _useState7 = useState({}),
    _useState8 = _slicedToArray(_useState7, 2),
    filters = _useState8[0],
    setFilters = _useState8[1];
  var _useState9 = useState(''),
    _useState10 = _slicedToArray(_useState9, 2),
    pageTitle = _useState10[0],
    setPageTitle = _useState10[1];
  var _useState11 = useState({}),
    _useState12 = _slicedToArray(_useState11, 2),
    mappedFilters = _useState12[0],
    setMappedFilters = _useState12[1];
  var _useState13 = useState(''),
    _useState14 = _slicedToArray(_useState13, 2),
    date_from = _useState14[0],
    setDateFrom = _useState14[1];
  var _useState15 = useState(''),
    _useState16 = _slicedToArray(_useState15, 2),
    date_to = _useState16[0],
    setDateTo = _useState16[1];
  var handleDataFetching = /*#__PURE__*/function () {
    var _ref2 = _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee() {
      var urlToFetch,
        res,
        _args = arguments;
      return _regeneratorRuntime().wrap(function _callee$(_context) {
        while (1) switch (_context.prev = _context.next) {
          case 0:
            urlToFetch = _args.length > 0 && _args[0] !== undefined ? _args[0] : defaultUrl;
            setDataLoaded(false);
            _context.next = 4;
            return fetchData(urlToFetch);
          case 4:
            res = _context.sent;
            if (res.success) {
              setData(res.data['payload']);
              setAdditionalData(res.data['additional_data']);
              setDataLoaded(true);
            }
          case 6:
          case "end":
            return _context.stop();
        }
      }, _callee);
    }));
    return function handleDataFetching() {
      return _ref2.apply(this, arguments);
    };
  }();

  /**
   * @method setFilterKeys
   * @description Sets the filters keys
   * @param {Object} otherFilters
   * @returns {void}
   */
  var setFilterKeys = function setFilterKeys(otherFilters) {
    var newOtherFilters = {};
    for (var key in otherFilters) {
      // rename otherFilters key with underscore and lowercase
      newOtherFilters[key.replace(/\s/g, '_').toLowerCase()] = otherFilters[key];
    }
    setFilters(_objectSpread(_objectSpread({}, filters), newOtherFilters));
  };

  /**
   * @method removeFilter
   * @description Removes a filter from the filters
   * @param {string} filter key to remove from filters
   * @returns {void}
   */
  var removeFilter = function removeFilter(filter) {
    filter = filter.replace(/\s/g, '_').toLowerCase();
    setFilters(function (current) {
      var existing_filters = _objectSpread({}, current);
      delete existing_filters[filter];
      return existing_filters;
    });
  };

  /**
   * @method handleFiltersOnClick
   * @description Handles the filters on click for the custom select
   * @returns {void}
   */
  var handleFiltersOnClick = function handleFiltersOnClick() {
    var selectItems = $('.custom-select .select-items');
    // remove click event listener from the custom select
    $(selectItems).off('click');
    $(selectItems).on('click', function (e) {
      var selected_item = $(this).find('.same-as-selected');
      var name = selected_item.text();
      var value = selected_item.data('value');
      name = name.replace(/\s/g, '_').toLowerCase();
      setFilterKeys(_defineProperty({}, name, ''));
      setMappedFilters(_objectSpread(_objectSpread({}, mappedFilters), {}, _defineProperty({}, name, value)));
      switchInputsBasedOnFilter(value);
    });
  };
  var date_filters = ['disbursed_at', 'repayment_date', 'updated_at', 'payment_date', 'due_date'];

  /**
   * @method filterInputChange
   * @description handles input filter input change event
   * @param {Element} e - The input being clicked
   * @returns {void}
   */
  var filterInputChange = function filterInputChange(e) {
    var input = $('input');
    // remove event listener from the input
    $(input).off('keyup');
    $(input).on('keyup', function (e) {
      var type = $(this).data('type');
      if (type === 'date-picker') {
        // console.log('date-picker');
        return;
      }
      var val = $(this).val();
      var key = $(this).attr('name').replace(/\s/g, '_').toLowerCase();
      var retrieval = $(this).data('retrieve');
      // update filter with new value
      setFilterKeys(_defineProperty({}, key, val));
      setMappedFilters(_objectSpread(_objectSpread({}, mappedFilters), {}, _defineProperty({}, key, retrieval)));
    });
  };

  /**
   * @method handleSelectChange
   * @description Handles the select change for the select filters except for the custom select
   * @returns {void}
   */
  var handleSelectChange = function handleSelectChange() {
    var selects = $('.filter-inputs').find('select');

    // remove event listener from the select
    $(selects).off('change');
    $(selects).on('change', function (e) {
      var name = $(this).attr('name');
      var retrieval = $(this).data('retrieve');
      var value = $(this).val();
      if (!(name in mappedFilters)) {
        var key = name.replace(/\s/g, '_').toLowerCase();
        setFilterKeys(_defineProperty({}, key, value));
        setMappedFilters(_objectSpread(_objectSpread({}, mappedFilters), {}, _defineProperty({}, key, retrieval)));
      } else {
        setFilterKeys(_defineProperty({}, name, value));
      }
    });
  };

  /**
   * @method handleDatePickersChange
   * @description handles input change for the date pickers
   * @returns {void}
   */
  var handleDatePickersChange = function handleDatePickersChange() {
    var datePickers = $('.filter-inputs').find('.date-picker input');

    // remove event listener from the date pickers
    $(datePickers).off('change');
    $(datePickers).on('change', function (e) {
      var activeFilter = $(this).attr('name').replace(/\s/g, '_').toLowerCase();
      var val = $(this).val();
      var retrieval = $(this).data('retrieve');
      var duration = $(this).data('duration');
      if (activeFilter !== '') {
        // update filter with new value
        if (duration === 'date_from') {
          setDateFrom(val);
          setFilterKeys(_defineProperty({}, activeFilter, "".concat(val, "-").concat(date_to)));
        } else {
          setDateTo(val);
          setFilterKeys(_defineProperty({}, activeFilter, "".concat(date_from, "-").concat(val)));
        }
        setMappedFilters(_objectSpread(_objectSpread({}, mappedFilters), {}, _defineProperty({}, activeFilter, retrieval)));
      }
    });
  };
  var checkWhetherNeedsAdditionalData = function checkWhetherNeedsAdditionalData(entry) {
    var keysForAdditionalData = ['loan'];
    var newEntry = entry;
    keysForAdditionalData.forEach(function (key) {
      if (key in entry) {
        newEntry = additionalData[entry[key]];
      }
    });
    return newEntry;
  };

  /**
   * @method traverseEntryWithStringKey
   * @description Returns the traversed entry depending on the key provided
   * @param {Object} entry
   * @param {string} key
   * @returns {string} traversed value, must be string or integer
   */
  var traverseEntryWithStringKey = function traverseEntryWithStringKey(entry, key) {
    var split_mapped_key = mappedFilters[key].split('.');
    var value = null;
    if (!(split_mapped_key[0] in entry)) {
      entry = checkWhetherNeedsAdditionalData(entry);
    }
    split_mapped_key.forEach(function (k) {
      if (value === null) {
        value = entry[k];
      } else {
        value = value[k];
      }
    });
    return value;
  };

  /**
   * @method filterData
   * @description Filters the data based on the filters
   * @returns {Array} of the filtered data
   */
  var filterData = function filterData() {
    var filteredData = data;
    var _loop = function _loop() {
      var _Object$entries$_i = _slicedToArray(_Object$entries[_i], 2),
        key = _Object$entries$_i[0],
        val = _Object$entries$_i[1];
      if (key !== undefined && val !== '') {
        if (date_filters.includes(mappedFilters[key])) {
          var dates = val.split('-');
          // date today with slashes
          var date_today = new Date().toISOString().split('T')[0];
          // filteredData = filteredData.filter(loan => dateBetweenRange(traverseEntryWithStringKey(loan, key).toString().toLowerCase(), dates[0] || date_today, dates[1] || ''));
          filteredData = filteredData.filter(function (loan) {
            return dateBetweenRange(traverseEntryWithStringKey(loan, key) === null ? '' : traverseEntryWithStringKey(loan, key).toString().toLowerCase(), dates[0] || date_today, dates[1] || '');
          });
        } else {
          var newVals = val.split('|');
          // handling or in values ie, pending|disbursed etc
          var newData = [];
          newVals.forEach(function (newVal) {
            newVal = newVal === 'null' ? null : newVal;
            var results = filteredData.filter(function (loan) {
              return (typeof traverseEntryWithStringKey(loan, key) === 'string' || typeof traverseEntryWithStringKey(loan, key) === 'number' || typeof traverseEntryWithStringKey(loan, key) === 'boolean') && newVal !== null ? traverseEntryWithStringKey(loan, key).toString().toLowerCase().includes(newVal.toLowerCase()) : traverseEntryWithStringKey(loan, key) === newVal;
            });
            newData.push.apply(newData, _toConsumableArray(results));
          });
          filteredData = newData;
        }
      }
    };
    for (var _i = 0, _Object$entries = Object.entries(filters); _i < _Object$entries.length; _i++) {
      _loop();
    }
    return filteredData;
  };
  var loadQueryParamsFilters = function loadQueryParamsFilters() {
    var mappedFiltersKeys = {};
    var filters = {};
    var params = queryParams.entries();
    var keys = Object.keys(params);
    var title = keys.find(function (key) {
      return key.includes('title');
    });
    if (title) {
      // Show the title of the page in near the main title
      $('#page-title').text(capitalize(params.title));
      setPageTitle(params.title);
      // remove title from the query params
      keys.splice(keys.indexOf(title), 1);
    }
    keys.forEach(function (key, index) {
      if (index % 2 === 0) {
        filters[key] = params[key];
        var retrieval = "".concat(key, "_retrieval");
        mappedFiltersKeys[key] = params[retrieval];
      }
    });
    return {
      filters: filters,
      mappedFiltersKeys: mappedFiltersKeys
    };
  };
  var setDefaultFilters = function setDefaultFilters() {
    // const branchValue = $('select[name="branch"]').val();
    var queryParams = loadQueryParamsFilters();
    var filters = queryParams.filters,
      mappedFiltersKeys = queryParams.mappedFiltersKeys;
    // filters.branch = branchValue;
    setFilterKeys(_objectSpread({}, filters));
    // mappedFiltersKeys.branch = 'branch.id';
    setMappedFilters(_objectSpread({}, mappedFiltersKeys));
  };
  useEffect(function () {
    _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee2() {
      return _regeneratorRuntime().wrap(function _callee2$(_context2) {
        while (1) switch (_context2.prev = _context2.next) {
          case 0:
            // loadQueryParamsFilters();
            setDefaultFilters();
            handleDataFetching();
          case 2:
          case "end":
            return _context2.stop();
        }
      }, _callee2);
    }))();
  }, []);
  handleFiltersOnClick();
  filterInputChange();
  handleSelectChange();
  handleDatePickersChange();
  var filteredData = filterData();

  // Provision to arrange installments
  if (sectionPageName !== null) {
    // SORTED - (by loan id desceding, due date ascending) - WITH TOTALS
    // Function to sort the array by loan ID (descending) and due date (ascending)
    var sortByLoanAndDate = function sortByLoanAndDate(arr) {
      return arr.sort(function (a, b) {
        // If loan IDs are different, sort by loan ID in descending order (larger loan ID first)
        if (a.loan !== b.loan) {
          return b.loan - a.loan;
        }
        // If loan IDs are the same, sort by due date in ascending order (earlier due date first)
        return new Date(a.due_date) - new Date(b.due_date);
      });
    };

    // Function to add totals objects for each loan group
    var addTotals = function addTotals(sortedArray) {
      // Reduce function to group objects by their "loan" ID property
      var loanGroups = sortedArray.reduce(function (groups, item) {
        var key = item.loan; // Use "loan" property as the grouping key
        // Initialize an object for the current loan group if it doesn't exist
        groups[key] = groups[key] || _objectSpread(_objectSpread({}, item), {}, {
          amount: 0,
          amount_paid: 0
        });
        // Accumulate total amount and amount_paid for the current loan group
        groups[key].amount += item.amount;
        groups[key].amount_paid += item.amount_paid;
        // return
        return groups;
      }, {});

      // Create a new array to hold the sorted data with totals objects
      var withTotals = [];
      var lastLoan = null; // Keep track of the previously encountered loan ID

      // Iterate through the sorted array in reverse order (from the end)
      for (var i = sortedArray.length - 1; i >= 0; i--) {
        var currentItem = sortedArray[i];
        // Check if we encountered a new loan group (different loan ID)
        if (currentItem.loan !== lastLoan) {
          // Create a totals object for the new loan group from the corresponding group data
          var totalItem = _objectSpread({}, loanGroups[currentItem.loan]);
          // Set the status property of the totals object to match the current item's status
          totalItem.status = currentItem.status;
          // Set cycle_number and due_date to null for the totals object
          totalItem.cycle_number = null;
          totalItem.due_date = null;
          // Add the totals object to the end of the "withTotals" array
          withTotals.push(totalItem);
          // Update the lastLoan variable to track the current loan group
          lastLoan = currentItem.loan;
        }
        // Add the original item (not a totals object) to the "withTotals" array
        withTotals.push(currentItem);
      }
      // Reverse the "withTotals" array to get the desired order with totals objects at the end
      return withTotals.reverse();
    };

    // Sort a copy of the original array to avoid mutation
    filteredData = addTotals(sortByLoanAndDate(filteredData.slice()));
  }
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(DisplayFilters, {
    filters: filters,
    removeFilter: removeFilter
  }), dataLoaded ? /*#__PURE__*/React.createElement(Content, {
    filters: filters,
    removeFilter: removeFilter,
    data: filteredData,
    additionalData: additionalData,
    pageTitle: pageTitle
  }) : /*#__PURE__*/React.createElement(DataSpinner, {
    height: '350px'
  }));
};
var allocation_types = {
  '0': 'Membership fee',
  '1': 'Cash collateral',
  '2': 'Insurance fee',
  '3': 'Processing fee',
  '4': 'Loan installment',
  '5': 'Penalty',
  '6': 'Default recovery fee',
  '7': 'Principal'
};

/**
 * 
 * @method DisplayFilters
 * @description Displays the filters to the webpage
 * @param {Object} props { filters - filters applied, removeFilter - state method to remove filter }
 * @returns {JSX}
 */
var DisplayFilters = function DisplayFilters(_ref4) {
  var filters = _ref4.filters,
    removeFilter = _ref4.removeFilter;
  var isFilters = Object.keys(filters).length > 0;
  var _React$useState = React.useState({
      'payment_mode': {
        '0': 'Cash',
        '1': 'STK push',
        '2': 'Mpesa C2B',
        '3': 'Bank',
        '4': 'Collateral tr ..'
      },
      'status': {
        '0': 'BM Approval',
        '1': 'CM Approval',
        '2': 'Pending dis..',
        '3': 'Active',
        '4': 'Closed',
        '5': 'Defaulted',
        '-1': 'Rejected'
      },
      'payment_status': {
        'true': 'Resolved',
        'false': 'Pending'
      },
      'allocation_type': allocation_types,
      'installment_status': {
        '0': 'pending',
        '1': 'partial',
        '2': 'paid',
        '3': 'defaulted'
      }
    }),
    _React$useState2 = _slicedToArray(_React$useState, 2),
    valuesToStrings = _React$useState2[0],
    setValueStrings = _React$useState2[1];

  /**
   * @method transformPayload
   * @description Transforms the payload and map ids to their object data
   * @param {Object} data
   * @returns {Object} transformed data
   */
  var transformPayload = function transformPayload(data) {
    var payload = {};
    data.forEach(function (entry) {
      payload[entry.id] = entry;
    });
    return payload;
  };

  /**
   * @method filterData
   * @description Filters the data based on the filters
   * @returns {Object} of the filtered data
   */
  var filterData = /*#__PURE__*/function () {
    var _ref5 = _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee3() {
      var branches, clusters;
      return _regeneratorRuntime().wrap(function _callee3$(_context3) {
        while (1) switch (_context3.prev = _context3.next) {
          case 0:
            _context3.next = 2;
            return fetchData('/api/branches');
          case 2:
            branches = _context3.sent;
            _context3.next = 5;
            return fetchData('/api/clusters');
          case 5:
            clusters = _context3.sent;
            return _context3.abrupt("return", {
              branches: transformPayload(branches.data.payload),
              clusters: transformPayload(clusters.data.payload)
            });
          case 7:
          case "end":
            return _context3.stop();
        }
      }, _callee3);
    }));
    return function filterData() {
      return _ref5.apply(this, arguments);
    };
  }();

  /**
   * @method getFilterVal
   * @description Gets the filter name from the state
   * @param {String} filter - the filter name
   * @returns {String} the filter name
   */
  var getFilterVal = function getFilterVal(filter) {
    var val = filters[filter];
    if (typeof val === 'string') {
      val = val.split('|');
    }
    if (filter in valuesToStrings) {
      var item = valuesToStrings[filter][filters[filter]];
      if (item === undefined && _typeof(val) === 'object') {
        item = "".concat(valuesToStrings[filter][val[0]], "|").concat(valuesToStrings[filter][val[1]]);
      }
      return item.name || item;
    }
    return filters[filter];
  };
  React.useEffect(function () {
    _asyncToGenerator(/*#__PURE__*/_regeneratorRuntime().mark(function _callee4() {
      var _yield$filterData, clusters, branches, new_data;
      return _regeneratorRuntime().wrap(function _callee4$(_context4) {
        while (1) switch (_context4.prev = _context4.next) {
          case 0:
            _context4.next = 2;
            return filterData();
          case 2:
            _yield$filterData = _context4.sent;
            clusters = _yield$filterData.clusters;
            branches = _yield$filterData.branches;
            new_data = {
              'cluster': clusters,
              'branch': branches
            };
            setValueStrings(_objectSpread(_objectSpread({}, valuesToStrings), new_data));
          case 7:
          case "end":
            return _context4.stop();
        }
      }, _callee4);
    }))();
  }, []);
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("hr", null), /*#__PURE__*/React.createElement("div", {
    className: "applied-filters flex-row-left vert-hor-center"
  }, /*#__PURE__*/React.createElement("div", {
    style: {
      marginRight: '10px'
    }
  }, /*#__PURE__*/React.createElement("p", {
    className: "fs-0-8"
  }, "Filters:")), /*#__PURE__*/React.createElement("p", {
    className: "filters-list"
  }, isFilters ? Object.keys(filters).map(function (filter, index) {
    return /*#__PURE__*/React.createElement("span", {
      className: "applied-filter",
      key: index
    }, /*#__PURE__*/React.createElement("span", {
      className: "key-val-pair"
    }, /*#__PURE__*/React.createElement("span", {
      className: "key"
    }, capitalize(filter.replace(/_/g, ' ')) === 'Group Member' || capitalize(filter.replace(/_/g, ' ')) === 'Group Member.is Individual Member' ? 'Individual Member' : capitalize(filter.replace(/_/g, ' '))), ":", /*#__PURE__*/React.createElement("span", {
      className: "value dull-black normal-weight"
    }, " ", getFilterVal(filter))), /*#__PURE__*/React.createElement("span", {
      className: "icon",
      onClick: function onClick() {
        return removeFilter(filter);
      }
    }, /*#__PURE__*/React.createElement("i", {
      className: "fi fi-rs-cross-small"
    })));
  }) : /*#__PURE__*/React.createElement("span", {
    className: "fs-0-8 dull-black"
  }, "No applied filters"))), /*#__PURE__*/React.createElement("hr", null));
};

/**
 * @method queryParams
 * @description Returns the query params for the current page
 * @returns {object}
 */
var queryParams = {
  searchParams: new URLSearchParams(window.location.search),
  get: function get(key) {
    return this.searchParams.get(key);
  },
  entries: function entries() {
    return Object.fromEntries(this.searchParams.entries());
  }
};

/**
 * @method ContentLoader
 * @description Loads the content to the webpage
 * @returns {JSX}
 */
var ContentLoader = function ContentLoader(_ref7) {
  var RowHeader = _ref7.RowHeader,
    RowFooter = _ref7.RowFooter,
    Row = _ref7.Row,
    data = _ref7.data,
    pageName = _ref7.pageName,
    additionalData = _ref7.additionalData;
  // pagination variables
  var _useState17 = useState(1),
    _useState18 = _slicedToArray(_useState17, 2),
    page = _useState18[0],
    setPage = _useState18[1];
  var data_length = data.length;
  var itemsPerPage = 20;
  var start = (page - 1) * itemsPerPage;
  var end = start + itemsPerPage;
  var totalPages = Math.ceil(data_length / itemsPerPage);
  return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
    className: "rows"
  }, data_length > 0 ? /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(RowHeader, null), data.slice(start, end).map(function (item, index) {
    return /*#__PURE__*/React.createElement(Row, {
      data: item,
      key: index,
      additionalData: additionalData
    });
  }), /*#__PURE__*/React.createElement(RowFooter, {
    data: data,
    additionalData: additionalData
  }), /*#__PURE__*/React.createElement(PaginationButtons, {
    page: page,
    setPage: setPage,
    totalPages: totalPages
  })) : /*#__PURE__*/React.createElement(NoDataFound, {
    pageName: pageName
  })));
};

/**
 * @method NoDataFound
 * @description Displays the no data found message to the webpage when no data is found
 * @returns {JSX}
 */
var NoDataFound = function NoDataFound(_ref8) {
  var pageName = _ref8.pageName;
  return /*#__PURE__*/React.createElement("div", {
    className: "flex-col-center vert-hor-center",
    style: {
      height: '60vh'
    }
  }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("img", {
    src: "/static/images/stickers/no-data.png",
    alt: "no-data-found"
  })), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", {
    className: "dull-black"
  }, "No ", /*#__PURE__*/React.createElement("span", {
    className: "bold black"
  }, pageName.toLowerCase()), " data found.")));
};