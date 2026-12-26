import * as d3 from "d3"
import { useEffect, useMemo, useRef } from "preact/hooks"
import { buildGraph, type GraphNode } from "@/lib/analysis"
import type { Row } from "@/lib/api"
import { ChartCard, useWidth } from "./chart-card"

type Node = GraphNode & d3.SimulationNodeDatum
type Link = d3.SimulationLinkDatum<Node>

const KINDS = {
  skill: { name: "Skill", color: "var(--series-1)", shape: d3.symbolCircle, size: 170 },
  domain: { name: "Domain", color: "var(--series-2)", shape: d3.symbolDiamond, size: 170 },
  company: { name: "Company", color: "var(--series-3)", shape: d3.symbolSquare, size: 90 },
  role: { name: "Role", color: "var(--node-neutral)", shape: d3.symbolTriangle, size: 50 },
}
const H = 620
const path = (kind: GraphNode["kind"], scale = 1) =>
  d3.symbol(KINDS[kind].shape, KINDS[kind].size * scale)() ?? ""

export function Network({ rows }: { rows: Row[] }) {
  const [ref, width] = useWidth()
  const svgRef = useRef<SVGSVGElement>(null)
  const graph = useMemo(() => buildGraph(rows, 25), [rows])

  useEffect(() => {
    if (!svgRef.current || !width) return
    const nodes: Node[] = graph.nodes.map((n) => ({ ...n }))
    const links: Link[] = graph.links.map((l) => ({ ...l }))
    const near = new Map(nodes.map((n) => [n.id, new Set([n.id])]))
    for (const l of graph.links) {
      near.get(l.source)!.add(l.target)
      near.get(l.target)!.add(l.source)
    }

    // Name every skill, and the domains with enough roles to matter. The rest appear on hover.
    const named = new Set(
      nodes
        .filter((n) => n.kind === "skill" || (n.kind === "domain" && near.get(n.id)!.size > 4))
        .map((n) => n.id),
    )

    const simulation = d3
      .forceSimulation(nodes)
      .force("link", d3.forceLink<Node, Link>(links).id((d) => d.id).distance(55).strength(0.25))
      .force("charge", d3.forceManyBody().strength(-260).distanceMax(420))
      .force("collide", d3.forceCollide<Node>((d) => (d.kind === "skill" ? 26 : 14)))
      .force("x", d3.forceX(width / 2).strength(Math.min(0.09, (0.09 * H) / width)))
      .force("y", d3.forceY(H / 2).strength(0.12))
      .stop()
    simulation.tick(220) // settle before drawing, so nothing flies around on load

    const svg = d3.select(svgRef.current)
    svg.selectAll("*").remove()
    const view = svg.append("g")
    const line = view
      .append("g")
      .attr("stroke", "var(--node-neutral)")
      .selectAll("line")
      .data(links)
      .join("line")
    const mark = view
      .append("g")
      .selectAll<SVGGElement, Node>("g")
      .data(nodes)
      .join("g")
      .style("cursor", "grab")
    mark
      .append("path")
      .attr("d", (d) => path(d.kind))
      .attr("fill", (d) => KINDS[d.kind].color)
      .attr("stroke", "var(--card)")
      .attr("stroke-width", 2)
    mark
      .append("text")
      .text((d) => (d.label.length > 34 ? `${d.label.slice(0, 32)}…` : d.label))
      .attr("x", 11)
      .attr("dy", "0.32em")
      .attr("fill", "var(--foreground)")
      .attr("stroke", "var(--card)")
      .attr("stroke-width", 3)
      .attr("paint-order", "stroke")
      .style("font-size", "12px")
      .style("pointer-events", "none")

    const highlight = (id: string | null) => {
      const on = id ? near.get(id)! : null
      mark
        .attr("opacity", (d) => (!on || on.has(d.id) ? 1 : 0.12))
        .select("text")
        .attr("display", (d) => ((on ? on.has(d.id) : named.has(d.id)) ? null : "none"))
      line.attr("opacity", (l) => {
        const ends = [(l.source as Node).id, (l.target as Node).id]
        return !id ? 0.3 : ends.includes(id) ? 1 : 0.05
      })
    }
    const draw = () => {
      line
        .attr("x1", (l) => (l.source as Node).x!)
        .attr("y1", (l) => (l.source as Node).y!)
        .attr("x2", (l) => (l.target as Node).x!)
        .attr("y2", (l) => (l.target as Node).y!)
      mark.attr("transform", (d) => `translate(${d.x},${d.y})`)
    }
    draw()
    highlight(null)
    simulation.on("tick", draw)

    let pinned: string | null = null
    mark
      .on("mouseenter", (_, d) => pinned ?? highlight(d.id))
      .on("mouseleave", () => pinned ?? highlight(null))
      .on("click", (event, d) => {
        event.stopPropagation()
        pinned = pinned === d.id ? null : d.id
        highlight(pinned)
      })
      .call(
        d3
          .drag<SVGGElement, Node>()
          .on("start", (event, d) => {
            if (!event.active) simulation.alphaTarget(0.15).restart()
            d.fx = d.x
            d.fy = d.y
          })
          .on("drag", (event, d) => {
            d.fx = event.x
            d.fy = event.y
          })
          .on("end", (event, d) => {
            if (!event.active) simulation.alphaTarget(0)
            d.fx = d.fy = null
          }),
      )

    const zoom = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.2, 4])
      // Leave the plain wheel to the page, so scrolling past does not get stuck here.
      .filter((event) => (event.type === "wheel" ? event.ctrlKey || event.metaKey : !event.button))
      .on("zoom", (event) => {
        view.attr("transform", event.transform)
        // Labels stay readable at any zoom level.
        mark.select("text").style("font-size", `${12 / event.transform.k}px`)
      })
    svg.call(zoom).on("click", () => {
      pinned = null
      highlight(null)
    })
    const [x0, x1] = d3.extent(nodes, (n) => n.x!) as [number, number]
    const [y0, y1] = d3.extent(nodes, (n) => n.y!) as [number, number]
    if (nodes.length) {
      const k = Math.min(1.2, 0.92 * Math.min(width / (x1 - x0 + 120), H / (y1 - y0 + 60)))
      svg.call(
        zoom.transform,
        d3.zoomIdentity.translate(width / 2, H / 2).scale(k).translate(-(x0 + x1) / 2 - 30, -(y0 + y1) / 2),
      )
    }
    return () => void simulation.stop()
  }, [graph, width])

  return (
    <ChartCard
      title="How skills, roles and companies connect"
      note="Shows the 25 most requested skills. Point at anything to see its links, click to keep them, drag to move. Hold Ctrl and scroll to zoom."
      empty={!graph.nodes.length && "There are no jobs to connect."}
    >
      <ul className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {(Object.keys(KINDS) as GraphNode["kind"][]).map((kind) => (
          <li key={kind} className="flex items-center gap-1.5">
            <svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true">
              <path d={path(kind, kind === "role" ? 1.4 : 0.7)} fill={KINDS[kind].color} />
            </svg>
            {KINDS[kind].name}
          </li>
        ))}
      </ul>
      <div ref={ref} className="contain-inline-size">
        <svg
          ref={svgRef}
          width={width}
          height={H}
          role="img"
          aria-label="Network of skills, roles, companies and domains. The jobs table has the same information."
        />
      </div>
    </ChartCard>
  )
}