<!--
  This file is the "How to use" section at the top of the website's page.
  Write it like a README: ### for headings (the section itself is the big heading), - for lists, **bold**, [link text](https://...).
  Lines between these comment markers are not shown on the page.
  After editing: commit, push, git pull on the VPS. The page changes at once; the "Last updated" date
  changes after: sudo systemctl restart radikaryo-web
  To add a picture: put the PNG in static/images_how_to/ (for example static/images_how_to/zoom.png) and write
  ![Zoom](/images_how_to/zoom.png)   <- the address always ends in .png (or .jpg/.gif/.svg) and leaves out "static"
-->

RadiKaryo (Radiation-Affected DNA Illustrated with Karyograms)<sup><a id="cite-1" href="#ref-1">[1]</a></sup> is a C++ program that draws one karyogram per cell from 
Standard for DNA Damage (SDD)<sup><a id="cite-2" href="#ref-2">[2]</a></sup> or Standard for DNA Repair (SDR)<sup><a id="cite-3" href="#ref-3">[3]</a></sup> 
data, so you can see at a glance which chromosomes are damaged or mutated.

### Quick start

1. Under **Input SDD or SDR files**, choose **SDD** or **SDR**, then drop your file onto the dashed box, click **Choose File**,
   or paste the file's contents into the text box.
2. Under **Choose Genome Build**, choose a **Human** genome build (T2T-CHM13v2.0, GRCh38 or GRCh37), **Metacentric** or **User-defined**
   (then also give your cytoband or centromere file).
3. Click **Submit**.
4. When "Karyograms ready" appears, click **Open karyogram viewer** or **Download summary file**.

**For more information, see the [RadiKaryo Documentation](https://kildealab.github.io/docs-radikaryo/)<sup><a id="cite-4" href="#ref-4">[4]</a></sup>.**

Questions or problems: open an issue on [GitHub](https://github.com/kildealab/RadiKaryo)
or contact the [Kildea Lab](https://kildealab.com).

### Citations

[1] <span id="ref-1"></span>https://github.com/kildealab/RadiKaryo

[2] <span id="ref-2"></span>Schuemann, J., McNamara, A. L., Warmenhoven, J. W., Henthorn, N. T., Kirkby, K. J., Merchant, M. J., Ingram, S., Paganetti, H., Held, K. D., Ramos-Mendez, J., Faddegon, B., Perl, J., Goodhead, D. T., Plante, I., Rabus, H., Nettelbeck, H., Friedland, W., Kundrát, P., Ottolenghi, A., Baiocco, G., … McMahon, S. J. (2019). A New Standard DNA Damage (SDD) Data Format. Radiation research, 191(1), 76–92. https://doi.org/10.1667/RR15209.1

[3] <span id="ref-3"></span>https://github.com/Zhenlun/generate-standard-DNA-repair-with-medras-mc

[4] <span id="ref-4"></span>https://samyb-23.github.io/docs-radikaryo/ 
