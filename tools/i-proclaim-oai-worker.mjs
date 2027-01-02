const SITE = "https://i-proclaim.com/";
const REPOSITORY = "i-Proclaim Research Academy Journals";
const DATA = SITE + "journal-search-data.json";
const NS = "http://www.openarchives.org/OAI/2.0/";
const DC = "http://www.openarchives.org/OAI/2.0/oai_dc/";
const PAGE_SIZE = 75;
const journals = {
  abcjar: "ABC Journal of Advanced Research",
  ajhal: "Asian Journal of Humanity, Art and Literature",
  apjee: "Asia Pacific Journal of Energy and Environment",
  gdeb: "Global Disclosure of Economics and Business",
};
const formats = "<metadataFormat><metadataPrefix>oai_dc</metadataPrefix>" +
  "<schema>http://www.openarchives.org/OAI/2.0/oai_dc.xsd</schema>" +
  "<metadataNamespace>" + DC + "</metadataNamespace></metadataFormat>";
const required = {
  Identify: [], ListMetadataFormats: [], ListSets: [],
  GetRecord: ["identifier", "metadataPrefix"],
  ListIdentifiers: ["metadataPrefix"], ListRecords: ["metadataPrefix"],
};
const optional = {
  ListMetadataFormats: ["identifier"], ListIdentifiers: ["from", "until", "set"],
  ListRecords: ["from", "until", "set"],
};
const xml = value => String(value ?? "").replace(/[<>&"']/g, c =>
  ({"<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&apos;"})[c]);
const tag = (name, value) => "<" + name + ">" + xml(value) + "</" + name + ">";
const err = (code, message) => '<error code="' + code + '">' + xml(message) + "</error>";
const nsSchema = ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"';
const identifier = row => "oai:i-proclaim.com:" + row.url.replace(/^journals\//, "").replace(/\/$/, "");
const day = value => /^\d{4}-\d{2}-\d{2}$/.test(value) &&
  Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value;
const listVerb = verb => verb === "ListRecords" || verb === "ListIdentifiers";

let cache;
async function inventory() {
  if (cache && Date.now() < cache.expires) return cache;
  const response = await fetch(DATA, {headers: {"Accept": "application/json"}});
  if (!response.ok) throw new Error("Catalog unavailable");
  const records = (await response.json()).filter(row => row.type === "Research article" &&
    /^journals\/(abcjar|ajhal|apjee|gdeb)\/\d{4}\/\d+\/$/.test(row.url) &&
    row.journal?.toLowerCase() === row.url.split("/")[1] && row.title && row.authors);
  if (!records.length || new Set(records.map(identifier)).size !== records.length) {
    throw new Error("Invalid catalog");
  }
  records.sort((a,b) => identifier(a).localeCompare(identifier(b), "en"));
  const modified = response.headers.get("last-modified");
  if (!modified || !Number.isFinite(Date.parse(modified))) throw new Error("Catalog timestamp unavailable");
  const stamp = new Date(modified).toISOString().slice(0,10);
  const revision = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",
    new TextEncoder().encode(JSON.stringify([stamp, records])))), c => c.toString(16).padStart(2,"0")).join("");
  cache = {records, stamp, revision, expires: Date.now() + 60000};
  return cache;
}

function header(row, stamp) {
  return "<header>" + tag("identifier", identifier(row)) + tag("datestamp", stamp) +
    tag("setSpec", row.journal.toLowerCase()) + "</header>";
}

function record(row, stamp) {
  const landing = SITE + row.url;
  const values = [
    ["title", row.title],
    ...row.authors.split(/\s*;\s*/).filter(Boolean).map(name => ["creator", name]),
    ["date", row.year], ["type", "Text"], ["type", "journal article"],
    ["source", journals[row.journal.toLowerCase()]], ["publisher", "i-Proclaim Research Academy"],
    ["identifier", landing], ["relation", landing + "article.pdf"],
    ...(row.doi ? [["identifier", "https://doi.org/" + row.doi]] : []),
    ...(row.keywords ? [["subject", row.keywords]] : []),
  ];
  return "<record>" + header(row, stamp) + '<metadata><oai_dc:dc xmlns:oai_dc="' + DC +
    '" xmlns:dc="http://purl.org/dc/elements/1.1/"' + nsSchema +
    ' xsi:schemaLocation="' + DC + ' http://www.openarchives.org/OAI/2.0/oai_dc.xsd">' +
    values.filter(([,v]) => v).map(([k,v]) => tag("dc:" + k,v)).join("") + "</oai_dc:dc></metadata></record>";
}

function argumentsValid(args) {
  const verb = args.verb;
  if (!Object.hasOwn(required, verb)) return err("badVerb", "Choose a valid OAI-PMH verb.");
  if ("resumptionToken" in args && listVerb(verb)) {
    return Object.keys(args).length === 2 && args.resumptionToken ? "" :
      err("badArgument", "A resumption token must be used alone with its verb.");
  }
  const allowed = ["verb", ...required[verb], ...(optional[verb] || [])];
  if (Object.keys(args).some(k => !allowed.includes(k) || !args[k]) ||
      required[verb].some(k => !(k in args))) return err("badArgument", "Missing or unsupported arguments.");
  if (args.metadataPrefix && args.metadataPrefix !== "oai_dc") return err("cannotDisseminateFormat", "Only oai_dc is supported.");
  if (["from", "until"].some(k => k in args && !day(args[k])) ||
      (args.from && args.until && args.from > args.until)) return err("badArgument", "Use valid YYYY-MM-DD date bounds.");
  return "";
}

async function render(args, base) {
  const {records, stamp, revision} = await inventory();
  const verb = args.verb;
  if (verb === "Identify") return "<Identify>" + tag("repositoryName", REPOSITORY) +
    tag("baseURL",base) + tag("protocolVersion","2.0") + tag("adminEmail","support@i-proclaim.com") +
    tag("earliestDatestamp",stamp) + tag("deletedRecord","no") + tag("granularity","YYYY-MM-DD") + "</Identify>";
  if (verb === "ListSets") return "<ListSets>" + Object.entries(journals).map(([slug,title]) =>
    "<set>" + tag("setSpec",slug) + tag("setName",title) + "</set>").join("") + "</ListSets>";
  if (["GetRecord", "ListMetadataFormats"].includes(verb)) {
    const found = args.identifier && records.find(row => identifier(row) === args.identifier);
    if (args.identifier && !found) return err("idDoesNotExist","The article identifier was not found.");
    return verb === "GetRecord" ? "<GetRecord>" + record(found,stamp) + "</GetRecord>"
      : "<ListMetadataFormats>" + formats + "</ListMetadataFormats>";
  }
  let {from, until, set} = args;
  let offset = 0;
  if (args.resumptionToken) {
    try {
      const token = JSON.parse(atob(args.resumptionToken));
      if (token.verb !== verb || token.revision !== revision || !Number.isSafeInteger(token.offset) ||
          token.offset < PAGE_SIZE || token.offset % PAGE_SIZE ||
          Object.keys(token).some(k => !["verb","revision","from","until","set","offset"].includes(k)) ||
          argumentsValid({verb,metadataPrefix:"oai_dc",
            ...Object.fromEntries(["from","until","set"].filter(k => k in token).map(k => [k,token[k]]))})) throw Error();
      ({from,until,set,offset} = token);
    } catch { return err("badResumptionToken","The token is invalid or the catalog changed. Restart the request."); }
  }
  const selected = records.filter(row => (!set || row.journal.toLowerCase() === set) &&
    (!from || stamp >= from) && (!until || stamp <= until));
  if (!selected.length || offset >= selected.length) return args.resumptionToken
    ? err("badResumptionToken","The token does not identify a result page.") : err("noRecordsMatch","No matching articles.");
  const next = offset + PAGE_SIZE;
  const rows = selected.slice(offset,next).map(row => verb === "ListRecords" ? record(row,stamp) : header(row,stamp));
  const token = next < selected.length ? btoa(JSON.stringify({verb,revision,from,until,set,offset:next})) : "";
  if (token || args.resumptionToken) rows.push('<resumptionToken cursor="' + offset + '" completeListSize="' +
    selected.length + '">' + xml(token) + "</resumptionToken>");
  return "<" + verb + ">" + rows.join("") + "</" + verb + ">";
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (!["/", "/oai"].includes(url.pathname)) return new Response("Not found", {status:404});
    if (!["GET","POST"].includes(request.method)) return new Response("Method not allowed", {status:405,headers:{Allow:"GET, POST"}});
    const base = url.origin + url.pathname;
    let params = url.searchParams;
    if (request.method === "POST") {
      if (url.search || !request.headers.get("Content-Type")?.startsWith("application/x-www-form-urlencoded")) {
        return new Response("Expected form-encoded OAI-PMH parameters", {status:400});
      }
      const body = await request.text();
      if (body.length > 4096) return new Response("Request too large",{status:413});
      params = new URLSearchParams(body);
    }
    const args = Object.fromEntries(params);
    const problem = params.size !== Object.keys(args).length ? err("badArgument","Duplicate parameters.") : argumentsValid(args);
    try {
      const requestAttributes = problem ? "" : Object.entries(args).map(([k,v]) => " " + k + '="' + xml(v) + '"').join("");
      const body = problem || await render(args,base);
      const now = new Date().toISOString().replace(/\.\d{3}Z$/,"Z");
      return new Response('<?xml version="1.0" encoding="UTF-8"?>\n<OAI-PMH xmlns="' + NS + '"' + nsSchema +
        ' xsi:schemaLocation="' + NS + ' http://www.openarchives.org/OAI/2.0/OAI-PMH.xsd">' +
        tag("responseDate",now) + "<request" + requestAttributes + ">" + xml(base) + "</request>" + body + "</OAI-PMH>",
        {headers:{"Content-Type":"text/xml; charset=UTF-8","Cache-Control":"public, max-age=60"}});
    } catch {
      return new Response("Catalog temporarily unavailable. Retry later.", {status:503,headers:{"Retry-After":"120"}});
    }
  }
};
