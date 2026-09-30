import { NavLink, Outlet } from 'react-router-dom'
import { LayoutDashboard, Briefcase, FilePlus2, UserRound, Sparkles } from 'lucide-react'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', end: true, icon: LayoutDashboard },
  { to: '/applications', label: 'Applications', end: true, icon: Briefcase },
  { to: '/applications/new', label: 'Add Application', icon: FilePlus2 },
  { to: '/profile', label: 'Resume Viewer', icon: UserRound },
  { to: '/ats', label: 'Resume Generator', icon: Sparkles },
]

export default function AppShell() {
  return (
    <div className="flex min-h-screen flex-col bg-bg-main text-text-primary">
      <header className="sticky top-0 z-10 border-b border-border/80 bg-card/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1400px] items-center gap-8 px-6 py-3">
          <div className="flex items-center gap-3">
            <img src="/logo.png" alt="Resume Manager" className="h-9 w-9 rounded-lg shadow-sm" />
            <div className="leading-tight">
              <div className="text-[15px] font-extrabold tracking-tight">Resume Manager</div>
              <div className="text-[11px] text-text-secondary">Job Application Tracker</div>
            </div>
          </div>

          <nav className="flex flex-1 items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold transition-colors ${
                      isActive
                        ? 'bg-btn-primary text-white shadow-sm shadow-btn-primary/30'
                        : 'text-text-secondary hover:bg-hover hover:text-btn-primary'
                    }`
                  }
                >
                  <Icon size={16} strokeWidth={2.25} />
                  <span>{item.label}</span>
                </NavLink>
              )
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1400px] flex-1 overflow-y-auto px-6 py-6">
        <Outlet />
      </main>
    </div>
  )
}
