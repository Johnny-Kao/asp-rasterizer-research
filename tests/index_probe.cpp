// Synthetic algorithm-level benchmark only. Not the ASP native profile.
#include <algorithm>
#include <chrono>
#include <iostream>
#include <random>
#include <vector>
#include <boost/geometry.hpp>
#include <boost/geometry/index/rtree.hpp>
namespace bg=boost::geometry; namespace bi=boost::geometry::index;
using P=bg::model::point<double,2,bg::cs::cartesian>;
using B=bg::model::box<P>; using V=std::pair<B,size_t>;
using Clock=std::chrono::steady_clock;
int main(){
 for(int n:{10000,100000}) {
  std::mt19937 gen(42);std::uniform_real_distribution<double> u(0,10000);
  std::vector<V> boxes;std::vector<B> qs;
  for(int i=0;i<n;++i){double x=u(gen),y=u(gen);boxes.emplace_back(B(P(x,y),P(x+50,y+50)),i);}
  for(int i=0;i<2000;++i){double x=u(gen),y=u(gen);qs.emplace_back(P(x,y),P(x+100,y+100));}
  auto start=Clock::now();bi::rtree<V,bi::quadratic<16>> tree(boxes.begin(),boxes.end());auto build=Clock::now()-start;
  for(int repeat=0;repeat<3;++repeat){
   std::vector<std::vector<size_t>> expected;expected.reserve(qs.size());
   auto a=Clock::now();
   for(auto const&q:qs){std::vector<size_t> ids;for(auto const&v:boxes)if(bg::intersects(v.first,q))ids.push_back(v.second);expected.push_back(std::move(ids));}
   auto b=Clock::now();size_t hits=0;
   for(size_t i=0;i<qs.size();++i){std::vector<V> found;tree.query(bi::intersects(qs[i]),std::back_inserter(found));std::vector<size_t> ids;for(auto const&v:found)ids.push_back(v.second);std::sort(ids.begin(),ids.end());if(ids!=expected[i])return 1;hits+=ids.size();}
   auto c=Clock::now();
   std::cout<<"n="<<n<<" queries="<<qs.size()<<" hits="<<hits<<" repeat="<<repeat<<" build_ms="<<std::chrono::duration<double,std::milli>(build).count()<<" scan_ms="<<std::chrono::duration<double,std::milli>(b-a).count()<<" indexed_ms="<<std::chrono::duration<double,std::milli>(c-b).count()<<" ordered_id_parity=PASS\n";
  }
 }
}
