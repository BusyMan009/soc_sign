import { NavLink } from 'react-router-dom';

export default function Navbar() {
  return (
    <nav className="navbar">
      <div className="nav-inner">
        <NavLink to="/" className="nav-logo">
          <div className="logo-icon">🤟</div>
          <span className="logo-text">سنج لن</span>
        </NavLink>
        <div className="nav-links">
          <NavLink to="/translator" className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>المترجم</NavLink>
          <NavLink to="/learning"   className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>التعلّم</NavLink>
          <NavLink to="/streaming"  className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>البث المباشر</NavLink>
        </div>
        <NavLink to="/translator" className="btn-primary nav-cta">ابدأ الآن</NavLink>
      </div>
    </nav>
  );
}
