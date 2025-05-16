const DataSpinner = ({ height }) => {
  return (
    <div className="flex-col-center vert-hor-center" style={{ minHeight: '220px', height: height || '100%' }}>
      <div className="lds-ring"><div></div><div></div><div></div><div></div></div>
    </div>
  );
}
