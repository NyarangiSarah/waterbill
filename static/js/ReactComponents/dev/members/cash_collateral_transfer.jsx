const useState = React.useState;
const useEffect = React.useEffect;

/**
 * @method MemberComponent
 * @description Member component to display member collateral transfer details
 * @param {object} props
 * @return {JSX}
 */
const MemberComponent = ({ member, section }) => {
  const isMember = member.id !== undefined;

  const toggleSearchOverlay = () => {
    $('.member-search-overlay').toggleClass('hidden');
  }

  const img_url = isMember && member.attachments && member.attachments.profile_pic ? `/static/uploads/${member.attachments.profile_pic}` : '/static/images/prof-placeholder.png';

  return (
    <div className="flex-col-center vert-hor-center">
      <div className="member-img marg-tb-20" style={{ cursor: isMember && 'pointer' }} onClick={section == 'memberB' && isMember ? toggleSearchOverlay : () => null}>
        <img src={img_url} />
        {!isMember && (<div className="overlay" onClick={toggleSearchOverlay}></div>)}
      </div>
      <div className="txt-align-center member-content">
        <p className="bold fs-1-2">{isMember ? capitalize(member.name) : '-'}</p>
        <p className="dull-black">{member.id_no || '-'}</p>
        <p className="fs-0-8">Kes&nbsp;
          <b className="secondary-color bold" style={{ fontSize: '1rem' }}>
            {isMember ? numberWithCommas(parseInt(member.cash_collateral)) : '-'}</b>
          &nbsp; cash collateral</p>
      </div>
    </div>
  )
}

/**
 * @method MemberSearchOverlay
 * @description Member search overlay component
 * @param {object} props
 * @return {JSX}
 */
const MemberSearchOverlay = ({ members, setMemberB }) => {
  const [searchResults, setSearchResults] = useState([]);

  const toggleSearchResults = () => {
    $('.search-results').toggleClass('hidden');
  }

  const toggleSearchOverlay = () => {
    $('.member-search-overlay').toggleClass('hidden');
  }

  const searchMembersData = (e) => {
    const val = e.currentTarget.value;

    // if val in numeric search ids else search name
    if (val.match(/^\d+$/)) {
      const filtered_data = members.filter(d => d['id_no'].toString().includes(val));
      setSearchResults(filtered_data.slice(0, 5));
    } else {
      const filtered_data = members.filter(d => d.name.toLowerCase().includes(val.toLowerCase()));
      setSearchResults(filtered_data.slice(0, 5));
    }
  }

  return (
    <div className="member-search-overlay hidden">
      <div className="clickable-overlay" onClick={toggleSearchOverlay}></div>
      <div className="search-bar">
        <div className="search flex-row-center vert-hor-center" style={{ marginTop: '-150px' }}>
          <input type="text" placeholder="Search member by name or by ID Number" name="member-collateral-search-input"
            onChange={(e) => searchMembersData(e)} onFocus={toggleSearchResults} onBlur={toggleSearchResults} />
          <div className="search-icon">
            <i className="fi fi-rs-search"></i>
          </div>

          <div className="search-results hidden">
            {searchResults.length === 0 ?
              (<p className="no-result fs-0-8">No results found.</p>)
              :
              (
                <div className="list">
                  <table>
                    <thead style={{ top: '0' }}>
                      <tr>
                        <td>Member name</td>
                        <td>Phone</td>
                        <td>ID NO</td>
                        <td>Cash collateral</td>
                        <td>Group</td>
                        <td>Group ID</td>
                      </tr>
                    </thead>
                    <tbody className="td-height-37">
                      {searchResults.map((member, i) => (
                        <tr key={i} onClick={() => {
                          setMemberB(member);
                          toggleSearchOverlay();
                        }}>
                          <td className="name flex-row-left vert-hor-center">
                            <div className="icon">
                              <div className="outline"></div>
                              <i className="fi fi-rs-man-head"></i>
                            </div>
                            <p>{member.name}</p>
                          </td>
                          <td>{member.phone}</td>
                          <td>{member.id_no}</td>
                          <td>{numberWithCommas(member.cash_collateral)}</td>
                          <td>{member.group.name}</td>
                          <td>{member.group.id}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                </div>
              )
            }
          </div>

        </div>
      </div>
    </div>
  )
}

/**
 * @method CollateralTransfer
 * @description Collateral transfer component
 * @param {object} props
 * @return {JSX}
 */
const CollateralTransfer = ({ member_id }) => {
  const [data, setData] = useState([]);
  const [memberA, setMemberA] = useState({});
  const [memberB, setMemberB] = useState({});
  const [dataLoaded, setDataLoaded] = useState(false);
  const [cache, setCache] = useState({});

  const fetchData = async (urlToFetch) => {
    if (urlToFetch in cache) {
      return { success: true, data: cache[urlToFetch] };
    }
    try {
      let response = await fetch(urlToFetch);
      let json = await response.json();
      setCache({ ...cache, [urlToFetch]: json });
      return { success: true, data: json };
    } catch (error) {
      showNotification('error', `Error fetching ${baseSection} data`);
      return { success: false };
    }
  }

  const handleDataFetching = async (urlToFetch = sectionUrl) => {
    setDataLoaded(false);
    let res = await fetchData(urlToFetch);
    if (res.success) {
      setData(res.data['payload']);
      setDataLoaded(true);
    }
  }

  const handleMemberAFetching = async (urlToFetch = sectionUrl) => {
    setDataLoaded(false);
    let res = await fetchData(urlToFetch);
    if (res.success) {
      setMemberA({ ...memberA, ...res.data['payload'] });
      setDataLoaded(true);
    }
  }

  const triggerCollateralTransfer = async (e) => {
    const element = e.currentTarget;
    const form = $(e.currentTarget).closest('form');
    const data = form.serializeArray();

    if (validData(data, form)) {
      if (memberB.id === undefined) {
        showNotification('error', 'Please select a member to transfer collateral to.');
        return;
      } else if (parseInt(data[0].value) > memberA.cash_collateral) {
        showNotification('error', 'You do not have enough cash collateral complete transfer.');
        return;
      } else if (parseInt(data[0].value) <= 0) {
        showNotification('error', 'Please enter a valid amount to transfer. Amount must be greater than 0.');
        return;
      }
      const initial_text = element.innerHTML;
      $(element).prop('disabled', true).addClass('disabled').text('Transfering...');
      toggleProcessRequestOverlay();
      fetch(`/api/collateral/transfer/members/${memberA.id}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          member_a: memberA.id,
          member_b: memberB.id,
          amount: data[0].value
        })
      }).then(res => res.json())
        .then(res => {
          $(element).prop('disabled', false).removeClass('disabled').text(initial_text);
          toggleProcessRequestOverlay();
          if (res.success) {
            toggleClosingMemberExit();
            showNotification('success', 'Collateral transfer successful.');
            setTimeout(() => {
              window.location.reload();
            }, 1000);
          } else {
            showNotification('error', res['error'], 20);
          }
        }).catch(err => {
          toggleProcessRequestOverlay();
          $(element).prop('disabled', false).removeClass('disabled').text(initial_text);
          showNotification('error', err['error'], 20);
        });
    } else {
      showNotification('error', 'Please fill all required fields');
    }
  }

  useEffect(() => {
    (async () => {
      handleMemberAFetching(`/api/members/${member_id}`);
      handleDataFetching(`/api/members`);
    })();
  }, []);

  return (
    <React.Fragment>
      <MemberSearchOverlay members={data} setMemberB={setMemberB} />
      <div className="flex-row-space-between vert-hor-center">
        <p>Total cash collateral available</p>
        <p className="secondary-color fs-1-3 bold">KES {memberA.id !== undefined ? numberWithCommas(memberA.cash_collateral) : '-'}</p>
      </div>
      <hr />
      <div className="transfer-members">
        <div className="flex-row-center vert-hor-center">

          <MemberComponent member={memberA} />

          <div className="divider flex-col-center vert-hor-center">
            <div className="line"></div>
            <p className="transfer-indicator">Transfer cash collateral to</p>
            <form className={memberB.id !== undefined ? '' : 'hide'} id="collateral-transfer-form">
              <div className="flex-col-left vert-hor-center">
                <input type="number" name="amount" />
                <p className="error-txt hide"></p>
              </div>
              <div className="button">
                <button type="button" onClick={(e) => triggerCollateralTransfer(e)}>Transfer</button>
              </div>
            </form>
          </div>

          <MemberComponent member={memberB} section='memberB' />

        </div>
      </div>
    </React.Fragment>
  )
}

// Cash collateral transfer root
const cashCollateralTransferRoot = ReactDOM.createRoot(
  document.getElementById('collateral-transfer')
);

// Open component with memberA id as default prop
const memberAID = $('input[name="member_id"]').val();
cashCollateralTransferRoot.render(<CollateralTransfer member_id={memberAID} />);
