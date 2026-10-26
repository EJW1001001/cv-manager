import { useMemo, useState } from 'react'
import { Building2, ExternalLink, Globe, Search } from 'lucide-react'

interface JobSite {
  name: string
  url: string
}

interface JobSiteGroup {
  title: string
  icon: React.ElementType
  sites: JobSite[]
}

const JOB_SITE_GROUPS: JobSiteGroup[] = [
  {
    title: 'Costa Rica & LatAm job boards',
    icon: Globe,
    sites: [
      { name: 'CINDE Jobs', url: 'https://cindejobs.com/' },
      { name: 'LinkedIn Jobs Costa Rica', url: 'https://cr.linkedin.com/jobs/' },
      { name: 'Indeed Costa Rica', url: 'https://cr.indeed.com/' },
      { name: 'Get on Board', url: 'https://www.getonbrd.com/' },
      { name: 'Computrabajo Costa Rica', url: 'https://cr.computrabajo.com/' },
      { name: 'Tecoloco Costa Rica', url: 'https://www.tecoloco.co.cr/' },
      { name: 'Brete Costa Rica', url: 'https://www.brete.cr/' },
    ],
  },
  {
    title: 'Company careers',
    icon: Building2,
    sites: [
      { name: 'Microsoft Careers', url: 'https://jobs.careers.microsoft.com/' },
      { name: 'Amazon Jobs', url: 'https://www.amazon.jobs/' },
      { name: 'IBM Careers', url: 'https://www.ibm.com/careers' },
      { name: 'Oracle Careers', url: 'https://www.oracle.com/careers/' },
      { name: 'Intel Careers', url: 'https://jobs.intel.com/' },
      { name: 'Accenture Careers', url: 'https://www.accenture.com/us-en/careers' },
      { name: 'ServiceNow Careers', url: 'https://careers.servicenow.com/' },
      { name: 'Cisco Careers', url: 'https://jobs.cisco.com/' },
      { name: 'BairesDev Careers', url: 'https://www.bairesdev.com/careers/' },
    ],
  },
]

function domainOf(url: string) {
  return new URL(url).hostname.replace(/^www\./, '')
}

function SectionHeader({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-2 text-xs font-bold uppercase tracking-wide text-text-secondary">{children}</h2>
}

export default function JobSitesPage() {
  const [query, setQuery] = useState('')

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return JOB_SITE_GROUPS
    return JOB_SITE_GROUPS.map((group) => ({
      ...group,
      sites: group.sites.filter(
        (site) => site.name.toLowerCase().includes(q) || domainOf(site.url).includes(q),
      ),
    })).filter((group) => group.sites.length > 0)
  }, [query])

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold">Job Sites</h1>
          <p className="text-sm text-text-secondary">Quick links to job boards and company career pages.</p>
        </div>
        <div className="relative w-full sm:w-72">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-secondary" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter sites…"
            className="w-full rounded-lg border border-border bg-card py-2 pl-9 pr-3 text-sm outline-none transition-colors focus:border-btn-primary"
          />
        </div>
      </div>

      {groups.length === 0 && (
        <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center text-sm text-text-secondary shadow-sm">
          No sites match “{query}”.
        </div>
      )}

      {groups.map((group) => {
        const GroupIcon = group.icon
        return (
          <section key={group.title}>
            <SectionHeader>{group.title}</SectionHeader>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {group.sites.map((site) => (
                <a
                  key={site.url}
                  href={site.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="group flex items-center gap-4 rounded-2xl border border-border bg-card p-4 shadow-sm transition-colors hover:border-btn-primary hover:bg-hover"
                >
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-hover text-btn-primary">
                    <GroupIcon size={20} strokeWidth={2.25} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-bold group-hover:text-btn-primary">{site.name}</div>
                    <div className="truncate text-xs text-text-secondary">{domainOf(site.url)}</div>
                  </div>
                  <ExternalLink size={16} className="shrink-0 text-text-secondary group-hover:text-btn-primary" />
                </a>
              ))}
            </div>
          </section>
        )
      })}
    </div>
  )
}
